"""Run every system on every benchmark database and write the results table.

    python -m schema_archaeology.evaluate                    # no-LLM systems only
    python -m schema_archaeology.evaluate --systems agent,hybrid \\
        --models claude-sonnet-5-6 --runs 3 --max-usd 10

Each run is saved under results/<database>/<system>/run<n>/ as report.json
(what it claimed), score.json (how that scored) and, for LLM systems,
trace.jsonl (every step). Runs that are already there are skipped, so a
stopped evaluation picks up where it left off. --max-usd stops new LLM runs
from starting once that much has been spent in this invocation.

results/RESULTS.md and the short table in the README are built from those files
and nothing else.
"""

import argparse
import json
import os
from pathlib import Path
from statistics import mean

from .agent import SYSTEM_NOTES, SYSTEM_UNVERIFIED, SYSTEM_V2, Limits, Trace, run_agent
from .baselines import names_only_prompt, run_name_heuristic, run_one_call, single_shot_prompt
from .db import connect
from .llm import DEFAULT_MODEL, PRICES, ClaudeLLM
from .profiler import hints, profile, run_profiler
from .score import load_truth, score
from .tools import UNVERIFIED_TOOLS
from .tools_v2 import TOOLS_V2, ToolboxV2

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
PG = os.environ.get("ARCHAEOLOGY_PG", "postgresql://reader:reader@localhost:5432")

# name -> where the database is. The ground truth file has the same name.
DATASETS = {
    "chinook_seeded": f"{PG}/chinook_seeded",
    "sakila_seeded": f"{PG}/sakila_seeded",
    "chinook_obf": f"{PG}/chinook_obf",
    "sakila_obf": f"{PG}/sakila_obf",
    "heldout": str(ROOT / "data" / "heldout.sqlite"),
    "merged": str(ROOT / "data" / "merged.sqlite"),
    "fresh": str(ROOT / "data" / "fresh.sqlite"),
}
NO_LLM = ["name_heuristic", "profiler"]
PER_RUN_USD = 5.0  # the most one run may cost
LLM = ["names_only", "single_shot", "agent", "agent_unverified", "hybrid", "agent_v2", "agent_notes"]


def run_system(system, db, llm, trace, limits):
    """Run one system once and return its report."""
    if system == "name_heuristic":
        return run_name_heuristic(db)
    if system == "profiler":
        return run_profiler(db)
    if system == "names_only":
        return run_one_call(db, llm, names_only_prompt(db), trace).report
    if system == "single_shot":
        return run_one_call(db, llm, single_shot_prompt(db), trace).report
    if system == "agent":
        return run_agent(db, llm, limits, trace).report
    if system == "agent_unverified":
        return run_agent(db, llm, limits, trace, tools=UNVERIFIED_TOOLS,
                         system=SYSTEM_UNVERIFIED, verify=False).report
    if system == "hybrid":
        return run_agent(db, llm, limits, trace, hints=hints(profile(db))).report
    if system == "agent_v2":
        return run_agent(db, llm, limits, trace, tools=TOOLS_V2, system=SYSTEM_V2,
                         toolbox=ToolboxV2(db)).report
    if system == "agent_notes":
        return run_agent(db, llm, limits, trace, system=SYSTEM_NOTES).report
    raise ValueError(f"no such system: {system}")


def empty(folder):
    """Make the folder for a run, without what an earlier run left in it.

    With --force there can be a score from last time. The trace is overwritten
    from the first call on, so if the new run then isn't saved, the old score
    would sit next to a trace it has nothing to do with.
    """
    folder.mkdir(parents=True, exist_ok=True)
    for file in folder.glob("*.json*"):
        file.unlink()


def cut_off(report, limits):
    """Did the money for the whole evaluation run out in the middle of this run?

    Scoring it would punish it for coming last. PER_RUN_USD is something else:
    that's the run's own limit, like its steps, and hitting it is a result.
    """
    return report.get("run", {}).get("stopped") == "usd" and limits.usd < PER_RUN_USD


def evaluate(datasets, systems, models, runs, max_usd, steps, effort, force=False):
    spent = 0.0
    failures = 0
    for dataset in datasets:
        truth = load_truth(dataset)
        for system in systems:
            uses_llm = system in LLM
            for model in models if uses_llm else [None]:
                label = f"{system}@{model}" if model else system
                # the no-LLM systems give the same answer every time
                for n in range(1, (runs if uses_llm else 1) + 1):
                    folder = RESULTS / dataset / label / f"run{n}"
                    if (folder / "score.json").exists() and not force:
                        if uses_llm:
                            print(f"{dataset} {label} run{n} is already there, --runs counts it too")
                        continue
                    if uses_llm and spent >= max_usd:
                        print(f"skipping {dataset} {label} run{n}: spending cap reached")
                        continue
                    empty(folder)
                    db = connect(DATASETS[dataset])
                    llm = ClaudeLLM(model, effort) if uses_llm else None
                    trace = Trace(folder / "trace.jsonl") if uses_llm else None
                    limits = Limits(steps=steps, usd=min(PER_RUN_USD, max_usd - spent))
                    try:
                        report = run_system(system, db, llm, trace, limits)
                    except Exception as e:  # an API error shouldn't lose the other runs
                        failures += 1
                        print(f"{dataset} {label} run{n} failed: {type(e).__name__}: {e}")
                        db.close()
                        if failures >= 3:
                            print("three runs failed, stopping")
                            return spent
                        continue
                    run = report.get("run", {})
                    spent += run.get("usd", 0)
                    if run.get("stopped") == "error":
                        # spent money, but an interrupted run isn't a result
                        failures += 1
                        print(f"{dataset} {label} run{n} hit an API error, spent ${spent:.2f}. "
                              f"{trace.events[-2].get('error')}")
                        db.close()
                        if failures >= 3:
                            print("three runs failed, stopping")
                            return spent
                        continue
                    if cut_off(report, limits):
                        print(f"{dataset} {label} run{n} was cut off by the spending cap, "
                              f"not saved. Spent ${spent:.2f}.")
                        db.close()
                        continue
                    # saved first, it was paid for even if scoring it fails
                    save(folder / "report.json", report)
                    result = score(report, truth, db)
                    db.close()
                    save(folder / "score.json", result)
                    print(f"{dataset:15} {label:32} run{n}  F1 {result['f1']:.2f}  "
                          f"spent ${spent:.2f}")
    return spent


def save(path, data):
    path.write_text(json.dumps(data, indent=1, default=str) + "\n", "utf-8")


def summarize():
    """One row per (database, system): the mean and range over its runs."""
    rows = []
    for folder in sorted(RESULTS.glob("*/*")):
        runs = [(json.loads((r / "score.json").read_text("utf-8")),
                 json.loads((r / "report.json").read_text("utf-8")))
                for r in sorted(folder.glob("run*")) if (r / "score.json").exists()]
        if not runs:
            continue
        f1 = [s["f1"] for s, _ in runs]
        system, _, model = folder.name.partition("@")
        rows.append({
            "dataset": folder.parent.name,
            "system": system,
            "model": model or None,
            "runs": len(runs),
            "f1": mean(f1),
            "f1_min": min(f1),
            "f1_max": max(f1),
            "precision": mean(s["precision"] or 0 for s, _ in runs),
            "recall": mean(s["recall"] or 0 for s, _ in runs),
            "relationship_recall": mean(s["relationships"]["recall"] or 0 for s, _ in runs),
            "issue_recall": mean(s["issues"]["recall"] or 0 for s, _ in runs),
            "false_claims": mean(s["false"] for s, _ in runs),
            "rejected": mean(len(r.get("rejected", [])) for _, r in runs),
            "steps": mean(r.get("run", {}).get("steps", 0) for _, r in runs),
            "usd": mean(r.get("run", {}).get("usd", 0) for _, r in runs),
        })
        if "traps" in runs[0][0]:
            rows[-1]["traps"] = runs[0][0]["traps"]
            rows[-1]["trapped"] = mean(len(s["trapped"]) for s, _ in runs)
    return rows


# printed under a database's table in RESULTS.md
NOTES = {
    "fresh": "Haiku 5.5 ran on this one for three tests, each judged with its own runs only, in "
             "[exam-plan.md](../docs/exam-plan.md). The rows above hold all of them. Runs 1 to 5 of `agent` "
             "and `agent_v2` are the first test and 6 to 15 the second. Runs 16 to 25 of `agent` and 1 to 10 "
             "of `agent_notes` are the third.",
}


def table(rows):
    """The results as a Markdown table, one block per database."""
    order = {name: i for i, name in enumerate(NO_LLM + LLM)}
    out = []
    for dataset in DATASETS:
        mine = sorted((r for r in rows if r["dataset"] == dataset),
                      key=lambda r: (order.get(r["system"], 99), r["model"] or ""))
        if not mine:
            continue
        # only some databases have traps in their ground truth
        traps = "traps" in mine[0]
        out += [f"**{dataset}**", "",
                "| System | Model | Runs | Verified F1 (min-max) | Precision | Recall | "
                "Relationships found | Issues found | False claims | Rejected by verifier | "
                "Steps | $ per run |" + (" Fell for traps |" if traps else ""),
                "|---|---|---|---|---|---|---|---|---|---|---|---|" + ("---|" if traps else "")]
        for r in mine:
            spread = f" ({r['f1_min']:.2f}-{r['f1_max']:.2f})" if r["runs"] > 1 else ""
            llm = r["model"] is not None
            out.append(
                f"| {r['system']} | {r['model'] or '-'} | {r['runs']} | "
                f"{r['f1']:.2f}{spread} | {r['precision']:.2f} | {r['recall']:.2f} | "
                f"{r['relationship_recall']:.0%} | {r['issue_recall']:.0%} | "
                f"{r['false_claims']:.1f} | {r['rejected']:.1f} | "
                f"{'%.0f' % r['steps'] if llm else '-'} | {'%.2f' % r['usd'] if llm else '-'} |"
                + (f" {r['trapped']:.1f} of {r['traps']} |" if traps else "")
            )
        out.append("")
        if dataset in NOTES:
            out += [NOTES[dataset], ""]
    return "\n".join(out)


# What the README shows. Everything else is in RESULTS.md.
SHORT_DATASETS = {
    "heldout": "Held-out, 13 tables",
    "merged": "Two companies merged, 44 tables",
    "sakila_obf": "Sakila, names removed",
    "chinook_obf": "Chinook, names removed",
}
SHORT_SYSTEMS = {
    "name_heuristic": "Column names only, no LLM",
    "profiler": "Data profiler, no LLM",
    "single_shot": "One call, no tools",
    "agent": "**Agent**",
}


def short_table(rows):
    """Verified F1 only: systems down, databases across."""
    by_key = {(r["dataset"], r["system"], r["model"]): r for r in rows}
    lines = [f"| Verified F1 | {' | '.join(SHORT_DATASETS.values())} | $ per held-out run |",
             "|---|" + "---|" * (len(SHORT_DATASETS) + 1)]
    run_counts = set()
    for system, title in SHORT_SYSTEMS.items():
        # the cheapest model first
        for model in reversed(PRICES) if system in LLM else [None]:
            mine = [by_key.get((dataset, system, model)) for dataset in SHORT_DATASETS]
            if not any(mine):
                continue
            if model:
                run_counts |= {r["runs"] for r in mine if r}
                family, *version = model.removeprefix("claude-").split("-")
                name = f"{title}, {family.capitalize()} {'.'.join(version)}"
            else:
                name = title
            usd = mine[0]["usd"] if model and mine[0] else None
            # a tenth of a cent is a real price here, not zero
            usd = "-" if usd is None else f"{usd:.2f}" if usd >= 0.01 else f"{usd:.3f}"
            lines.append(f"| {name} | {' | '.join(short_cell(r) for r in mine)} | {usd} |")
    if run_counts:
        low, high = min(run_counts), max(run_counts)
        runs = f"{low} to {high}" if low != high else f"{low}"
        lines += ["", f"Mean of {runs} runs per model and database, with the lowest and highest "
                      "where they differ. A dash means not run."]
    return "\n".join(lines)


def short_cell(r):
    if r is None:
        return "-"
    mean_, low, high = (f"{r[k]:.2f}" for k in ("f1", "f1_min", "f1_max"))
    if r["model"] and r["runs"] == 1:
        return f"{mean_} (one run)"
    return mean_ if low == high else f"{mean_} ({low}-{high})"


START, END = "<!-- results:start -->", "<!-- results:end -->"
RESULTS_INTRO = """\
# Results

Written by `python -m schema_archaeology.evaluate` from the runs in this folder. Verified F1 is
the mean over the runs, with the lowest and highest. The other columns are means. What the
databases and systems are is in the [README](../README.md).
"""


def write_summary():
    rows = summarize()
    save(RESULTS / "summary.json", rows)
    text = table(rows)
    (RESULTS / "RESULTS.md").write_text(f"{RESULTS_INTRO}\n{text}", "utf-8")
    readme = ROOT / "README.md"
    content = readme.read_text("utf-8")
    if START in content and END in content:
        before, rest = content.split(START)
        after = rest.split(END)[1]
        readme.write_text(f"{before}{START}\n{short_table(rows)}\n{END}{after}", "utf-8")
    return text


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m schema_archaeology.evaluate")
    parser.add_argument("--datasets", default=",".join(DATASETS))
    parser.add_argument("--systems", default=",".join(NO_LLM))
    parser.add_argument("--models", default=DEFAULT_MODEL)
    parser.add_argument("--runs", type=int, default=3, help="runs per LLM system")
    parser.add_argument("--steps", type=int, default=60, help="step limit per agent run")
    parser.add_argument("--effort", default="medium")
    parser.add_argument("--max-usd", type=float, default=5.0,
                        help="stop starting LLM runs after this much is spent")
    parser.add_argument("--force", action="store_true", help="redo runs that exist")
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args(argv)
    if not args.summary_only:
        spent = evaluate(args.datasets.split(","), args.systems.split(","),
                         args.models.split(","), args.runs, args.max_usd, args.steps,
                         args.effort, args.force)
        print(f"\nspent about ${spent:.2f}\n")
    print(write_summary())


if __name__ == "__main__":
    main()
