"""Work out the three tests on `fresh` again from the committed runs.

docs/exam-plan.md fixed before each test which runs count, what is compared and
when a difference is real. This prints those numbers. It needs no model and no
database, only the score.json of each run, and it writes nothing.
"""

import itertools
import json
from pathlib import Path
from statistics import mean

RUNS = Path(__file__).resolve().parent.parent / "results" / "fresh"
SONNET, HAIKU = "claude-sonnet-5-6", "claude-haiku-5-5"

MEASURES = {
    "false claims": lambda score: score["false"],
    "problems found": lambda score: len(score["issues"]["found"]),
    "F1": lambda score: score["f1"],
}
# By the plan a difference in F1 also has to be at least this big.
SMALLEST = {"F1": 0.03}


def values(system, model, runs, measure):
    folder = RUNS / f"{system}@{model}"
    return [MEASURES[measure](json.loads((folder / f"run{n}" / "score.json").read_text("utf-8")))
            for n in runs]


def permutation_p(one, two):
    """How often a random split of all runs gives means at least this far apart.

    Tries every split, in both directions, so there is nothing random in it.
    """
    both = one + two
    total = sum(both)

    def gap(first):
        return abs(first / len(one) - (total - first) / len(two))

    seen = gap(sum(one))
    # the tiny tolerance is for sums that differ only by rounding
    splits = [gap(sum(split)) >= seen - 1e-12 for split in itertools.combinations(both, len(one))]
    return sum(splits) / len(splits)


def holm(ps):
    """Which of two tests are real: the smaller p needs 0.025, then the other 0.05."""
    small, large = sorted(ps, key=ps.get)
    first = ps[small] <= 0.025
    return {small: first, large: first and ps[large] <= 0.05}


def compare(other, model, runs_one, runs_two, measures):
    """Mean and p for each measure, for the plain agent against another version."""
    rows = {}
    for measure in measures:
        one, two = values("agent", model, runs_one, measure), values(other, model, runs_two, measure)
        rows[measure] = {"one": one, "two": two, "p": permutation_p(one, two),
                         "big enough": abs(mean(two) - mean(one)) >= SMALLEST.get(measure, 0)}
    return rows


def first_test():
    sonnet = compare("agent_v2", SONNET, range(1, 4), range(1, 4), ["false claims"])["false claims"]
    # 3 against 3: every run of one version has to beat every run of the other
    sonnet["real"] = max(sonnet["two"]) < min(sonnet["one"]) or max(sonnet["one"]) < min(sonnet["two"])
    haiku = compare("agent_v2", HAIKU, range(1, 6), range(1, 6), ["F1"])["F1"]
    haiku["real"] = haiku["p"] <= 0.05 and haiku["big enough"]
    return {"Sonnet 5.6, false claims": sonnet, "Haiku 5.5, F1": haiku}


def two_measures(other, runs_one, runs_two, measures):
    """The second and the third test: Haiku, two measures, Holm's rule."""
    rows = compare(other, HAIKU, runs_one, runs_two, measures)
    real = holm({measure: row["p"] for measure, row in rows.items()})
    for measure, row in rows.items():
        row["real"] = real[measure] and row["big enough"]
    return {f"Haiku 5.5, {measure}": row for measure, row in rows.items()}


def results():
    return {
        "First test, agent_v2 against agent": first_test(),
        "Second test, agent_v2 against agent, new runs": two_measures(
            "agent_v2", range(6, 16), range(6, 16), ["false claims", "F1"]),
        "Third test, agent_notes against agent": two_measures(
            "agent_notes", range(16, 26), range(1, 11), ["problems found", "F1"]),
    }


def main():
    for title, rows in results().items():
        print(title)
        for name, row in rows.items():
            verdict = "real" if row["real"] else "no measurable difference"
            print(f"  {name}: {mean(row['two']):.3f} against {mean(row['one']):.3f}, "
                  f"{len(row['two'])} runs each, p = {row['p']:.2g}: {verdict}")


if __name__ == "__main__":
    main()
