"""Run the systems on real databases that nobody planted anything in.

    python -m schema_archaeology.fieldtest                     # no-LLM systems
    python -m schema_archaeology.fieldtest --systems agent --runs 3 --max-usd 4

Build the databases first with scripts/load_field.py.

The benchmark has a weakness no benchmark of ours can fix: the same person
wrote the problems, the prompt and the answer key. Here the answers come from
the people who own the data. They documented which column refers to which
table, and that is what gets counted.

There is no F1, because there is no complete answer key. A documented
reference is found or missed, and that can be counted. Any other claim might be
true, so it's listed for a person to check instead of being called false. The
same goes for every data problem a system reports.

Results go in results/field/<database>/<system>/run<n>/. The table in
results/FIELD.md and results/field.json, which the demo site reads, are built
from those files. Once a person has gone through one run's data problems, their
answers go in results/field/<database>/review.json and are counted next to it.
"""

import argparse
import json

from .agent import Limits, Trace
from .db import connect
from .evaluate import (LLM, NO_LLM, PER_RUN_USD, RESULTS, ROOT, cut_off, empty, run_system,
                       save)
from .llm import DEFAULT_MODEL, ClaudeLLM
from .score import label, load_truth, norm

FIELD = {
    "ourairports": ROOT / "data" / "ourairports.sqlite",
    "nycflights": ROOT / "data" / "nycflights.sqlite",
}


# what a person can answer about one reported problem, and how FIELD.md says it
ANSWERS = {"wrong": "really wrong", "not_wrong": "not wrong", "mixed": "some of each",
           "unclear": "can't tell"}


def pairs(relationships):
    return {(norm(r["from"]), norm(r["to"])): label(r) for r in relationships}


def compare(report, truth):
    """Sort a report's claims into documented, missed and still to be checked."""
    documented = pairs(truth["relationships"])
    allowed = pairs(truth.get("allowed_relationships", []))
    claimed = pairs(report["relationships"])
    turned_down = pairs(r for r in report["rejected"] if r["type"] == "relationship")
    missed = [key for key in documented if key not in claimed]
    return {
        "documented": len(documented),
        "found": [documented[key] for key in documented if key in claimed],
        "missed": [documented[key] for key in missed],
        # the system was right about these and our own verifier said no
        "wrongly_rejected": [documented[key] for key in missed if key in turned_down],
        "to_check": [label for key, label in claimed.items()
                     if key not in documented and key not in allowed],
        "issues_to_check": [f"{i['table']}: {i['description']} ({i['rows']} rows)"
                            for i in report["issues"]],
    }


def run(datasets, systems, models, runs, max_usd, steps=60, effort="medium", force=False):
    spent = 0.0
    for dataset in datasets:
        truth = load_truth(dataset)
        for system, model in [(s, m) for s in systems for m in (models if s in LLM else [None])]:
            label = f"{system}@{model}" if model else system
            for n in range(1, (runs if model else 1) + 1):
                folder = RESULTS / "field" / dataset / label / f"run{n}"
                if (folder / "score.json").exists() and not force:
                    continue
                if model and spent >= max_usd:
                    print(f"skipping {dataset} {label} run{n}: spending cap reached")
                    continue
                empty(folder)
                db = connect(str(FIELD[dataset]))
                llm = ClaudeLLM(model, effort) if model else None
                trace = Trace(folder / "trace.jsonl") if model else None
                limits = Limits(steps=steps, usd=min(PER_RUN_USD, max_usd - spent))
                report = run_system(system, db, llm, trace, limits)
                db.close()
                spent += report.get("run", {}).get("usd", 0)
                stopped = report.get("run", {}).get("stopped")
                if stopped == "error" or cut_off(report, limits):
                    # an interrupted run would look like a system that found little
                    print(f"{dataset} {label} run{n} stopped on {stopped}, not saved, "
                          f"spent ${spent:.2f}")
                    continue
                result = compare(report, truth)
                save(folder / "report.json", report)
                save(folder / "score.json", result)
                print(f"{dataset:12} {label:30} run{n}  {len(result['found'])} of "
                      f"{result['documented']}  spent ${spent:.2f}")
    return spent


def person_checked(dataset):
    """Count the answers in review.json. Returns the run they're about and the counts.

    The file has {"run": "<system>/run<n>", "date": ..., "answers": {evidence id:
    one of ANSWERS}}, and may have "notes" and "first". "first" has the answers the
    person changed after seeing what an AI reviewer had said, as they were before.
    """
    path = RESULTS / "field" / dataset / "review.json"
    if not path.exists():
        return None, None
    review = json.loads(path.read_text("utf-8"))
    report = json.loads((path.parent / review["run"] / "report.json").read_text("utf-8"))
    answers = review["answers"]
    unknown = set(answers) - {issue["evidence"] for issue in report["issues"]}
    if unknown or not set(answers.values()) <= set(ANSWERS):
        raise ValueError(f"{path} doesn't fit the report of {review['run']}")
    counts = {answer: list(answers.values()).count(answer) for answer in ANSWERS}
    return review["run"], {"date": review["date"], **counts,
                           "changed_after_ai": len(review.get("first", {}))}


def summary():
    """One row of counts per run. With this few runs a mean would hide more than it shows."""
    rows = []
    for path in sorted((RESULTS / "field").glob("*/*/run*/score.json")):
        dataset, label, n = path.parts[-4:-1]
        system, _, model = label.partition("@")
        r = json.loads(path.read_text("utf-8"))
        rows.append({
            "dataset": dataset, "system": system, "model": model or None,
            "run": int(n.removeprefix("run")), "documented": r["documented"],
            **{key: len(r[key]) for key in ("found", "wrongly_rejected", "to_check",
                                            "issues_to_check")},
        })
        reviewed, counts = person_checked(dataset)
        if reviewed == f"{label}/{n}":
            rows[-1]["checked_by_person"] = counts
    return rows


INTRO = """\
# Field test: two public databases nobody planted anything in

Written by `python -m schema_archaeology.fieldtest` from the runs in `results/field/`, one row
per run. The owners of OurAirports and nycflights13 document which column refers to which
table, so that much is counted. There is no answer key for the data problems, so they are
counted and not judged. What this showed is in the
[README](../README.md#on-databases-nobody-planted-anything-in).

"""


def table(rows):
    lines = ["| Database | System | Run | Documented references found | "
             "Rejected by our verifier although documented | Other relationships claimed | "
             "Issues claimed, not checked |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        label = f"{r['system']}@{r['model']}" if r["model"] else r["system"]
        lines.append(f"| {r['dataset']} | {label} | {r['run']} | "
                     f"{r['found']} of {r['documented']} | {r['wrongly_rejected']} | "
                     f"{r['to_check']} | {r['issues_to_check']} |")
    for r in rows:
        if checked := r.get("checked_by_person"):
            counts = ", ".join(f"{checked[a]} {words}" for a, words in ANSWERS.items())
            lines += ["", f"{r['dataset']}, {r['system']}@{r['model']}, run {r['run']}: checked by "
                      f"a person on {checked['date']}: {counts}, of {r['issues_to_check']} issues. "
                      f"{checked['changed_after_ai']} of the answers were changed after seeing "
                      "an AI reviewer's."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m schema_archaeology.fieldtest")
    parser.add_argument("--datasets", default=",".join(FIELD))
    parser.add_argument("--systems", default=",".join(NO_LLM))
    parser.add_argument("--models", default=DEFAULT_MODEL)
    parser.add_argument("--runs", type=int, default=1, help="runs per LLM system")
    parser.add_argument("--steps", type=int, default=60, help="step limit per agent run")
    parser.add_argument("--effort", default="medium")
    parser.add_argument("--max-usd", type=float, default=4.0,
                        help="stop starting LLM runs after this much is spent")
    parser.add_argument("--force", action="store_true", help="redo runs that exist")
    args = parser.parse_args(argv)
    spent = run(args.datasets.split(","), args.systems.split(","), args.models.split(","),
                args.runs, args.max_usd, args.steps, args.effort, args.force)
    print(f"\nspent about ${spent:.2f}\n")
    rows = summary()
    save(RESULTS / "field.json", rows)
    (RESULTS / "FIELD.md").write_text(INTRO + table(rows), "utf-8")
    print(table(rows))


if __name__ == "__main__":
    main()
