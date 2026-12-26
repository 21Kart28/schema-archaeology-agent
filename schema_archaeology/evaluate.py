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
import sys
from collections import defaultdict
from contextlib import closing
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


def wanted(datasets, systems, models, runs):
    """Every run that was asked for: (dataset, system, model, n). No model without an LLM."""
    for dataset in datasets:
        for system in systems:
            for model in models if system in LLM else [None]:
                # the no-LLM systems give the same answer every time
                for n in range(1, (runs if model else 1) + 1):
                    yield dataset, system, model, n


def evaluate(datasets, systems, models, runs, max_usd, steps, effort, force=False):
    """Do the runs that aren't there yet. Returns the money spent and how many runs failed."""
    spent, failures = 0.0, 0
    truth = {dataset: load_truth(dataset) for dataset in datasets}
    for dataset, system, model, n in wanted(datasets, systems, models, runs):
        label = f"{system}@{model}" if model else system
        name = f"{dataset} {label} run{n}"
        folder = RESULTS / dataset / label / f"run{n}"
        if (folder / "score.json").exists() and not force:
            if model:
                print(f"{name} is already there, --runs counts it too")
            continue
        if model and spent >= max_usd:
            print(f"skipping {name}: spending cap reached")
            continue
        empty(folder)
        llm = ClaudeLLM(model, effort) if model else None
        trace = Trace(folder / "trace.jsonl") if model else None
        limits = Limits(steps=steps, usd=min(PER_RUN_USD, max_usd - spent))
        with closing(connect(DATASETS[dataset])) as db:
            failed = None
            try:
                report = run_system(system, db, llm, trace, limits)
            except Exception as e:  # an API error shouldn't lose the other runs
                report, failed = {}, f"failed: {type(e).__name__}: {e}"
            run = report.get("run", {})
            spent += run.get("usd", 0)
            if run.get("stopped") == "error":
                # spent money, but an interrupted run isn't a result
                failed = f"hit an API error, spent ${spent:.2f}. {trace.events[-2].get('error')}"
            if failed:
                failures += 1
                print(f"{name} {failed}")
                if failures >= 3:
                    print("three runs failed, stopping")
                    break
            elif cut_off(report, limits):
                print(f"{name} was cut off by the spending cap, not saved. Spent ${spent:.2f}.")
            else:
                # saved first, it was paid for even if scoring it fails
                save(folder / "report.json", report)
                result = score(report, truth[dataset], db)
                save(folder / "score.json", result)
                print(f"{dataset:15} {label:32} run{n}  F1 {result['f1']:.2f}  spent ${spent:.2f}")
    return spent, failures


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


# RESULTS.md shows the databases in this order: the three no model can have seen first,
# the two it may know by heart last
PAGE_ORDER = ["merged", "fresh", "heldout", "chinook_obf", "sakila_obf",
              "chinook_seeded", "sakila_seeded"]


def table(rows):
    """The results as a Markdown table, one block per database."""
    order = {name: i for i, name in enumerate(NO_LLM + LLM)}
    out = []
    for dataset in PAGE_ORDER:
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


def nice(model):
    """claude-haiku-5-5 is Haiku 5.5"""
    family, *version = model.removeprefix("claude-").split("-")
    return f"{family.capitalize()} {'.'.join(version)}".strip()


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
                name = f"{title}, {nice(model)}"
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


def bill():
    """One sentence: how many model runs are under results/, and what they cost.

    Counted from every report.json, so the field test and the injection test are in it.
    """
    runs, usd = defaultdict(int), defaultdict(float)
    for path in sorted(RESULTS.rglob("report.json")):
        model = path.parent.parent.name.partition("@")[2]
        if model:  # a system without a model has no bill
            runs[model] += 1
            usd[model] += json.loads(path.read_text("utf-8"))["run"]["usd"]
    if not runs:
        return ""
    parts = [f"{runs[model]} with {nice(model)} (${usd[model]:.2f})"
             for model in sorted(runs, key=runs.get, reverse=True)]
    return (f"Behind this page are {sum(runs.values())} model runs that cost "
            f"${sum(usd.values()):.2f} together: {', '.join(parts)}.")


START, END = "<!-- results:start -->", "<!-- results:end -->"
RESULTS_INTRO = """\
# Results

Written by `python -m schema_archaeology.evaluate` from the runs in this folder. Verified F1 is
the mean over the runs, with the lowest and highest. The other columns are means. What the
databases and systems are is in [benchmark.md](../docs/benchmark.md#the-systems). The README
calls `single_shot` "one call, no tools" and `name_heuristic` "column names only".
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
        block = "\n\n".join(part for part in (short_table(rows), bill()) if part)
        readme.write_text(f"{before}{START}\n{block}\n{END}{after}", "utf-8")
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
    failures = 0
    if not args.summary_only:
        spent, failures = evaluate(args.datasets.split(","), args.systems.split(","),
                                   args.models.split(","), args.runs, args.max_usd, args.steps,
                                   args.effort, args.force)
        print(f"\nspent about ${spent:.2f}\n")
    print(write_summary())
    if failures:
        # the tables above lack those runs, and a script that calls this should notice
        sys.exit(f"{failures} of the runs failed and are not in the tables")


if __name__ == "__main__":
    main()
