"""The numbers in docs/exam-plan.md are the ones that the committed runs give."""

from statistics import mean

import pytest

from exam import holm, permutation_p, results


def test_p_counts_the_splits_that_are_at_least_as_extreme():
    # 2 of the 20 ways to split six runs in halves: this one and its mirror image
    assert permutation_p([4, 5, 6], [1, 2, 3]) == pytest.approx(2 / 20)
    assert permutation_p([1, 2], [1, 2]) == 1


def test_holm_stops_at_the_first_p_that_is_too_big():
    assert holm({"a": 0.02, "b": 0.04}) == {"a": True, "b": True}
    assert holm({"a": 0.03, "b": 0.03}) == {"a": False, "b": False}
    assert holm({"a": 0.2, "b": 0.001}) == {"a": False, "b": True}


def test_the_verdicts_in_the_plan_come_out_again():
    first, second, third = results().values()
    got = {(n, name): (round(mean(row["one"]), 3), round(mean(row["two"]), 3), row["real"])
           for n, test in enumerate([first, second, third], 1) for name, row in test.items()}
    assert got == {
        (1, "Sonnet 5.6, false claims"): (0, 0, False),
        (1, "Haiku 5.5, F1"): (0.717, 0.782, False),
        (2, "Haiku 5.5, false claims"): (6.4, 5.2, False),
        (2, "Haiku 5.5, F1"): (0.719, 0.725, False),
        (3, "Haiku 5.5, problems found"): (2.6, 13.1, True),
        (3, "Haiku 5.5, F1"): (0.721, 0.860, True),
    }
    assert first["Haiku 5.5, F1"]["p"] == pytest.approx(0.087, abs=0.0005)
    assert second["Haiku 5.5, false claims"]["p"] == pytest.approx(0.29, abs=0.005)
    assert second["Haiku 5.5, F1"]["p"] == pytest.approx(0.78, abs=0.005)
    assert third["Haiku 5.5, problems found"]["p"] < 0.00004
