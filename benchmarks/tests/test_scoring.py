import pytest

from study_a.scoring import CUTOFFS, calibrate, choose_cutoff, score
from study_a.separate_tests import Answer

QUIET = Answer(None, None, ())


def test_cutoffs_match_the_spec():
    assert (CUTOFFS[0], CUTOFFS[1], CUTOFFS[-1], len(CUTOFFS)) == (0.0005, 0.001, 0.05, 100)


@pytest.mark.parametrize("slope", [0.5, 1, 1.7, 4, 30, 99])
def test_finds_the_same_cutoff_as_trying_them_all(slope):
    allowed = [cutoff for cutoff in CUTOFFS if slope * cutoff <= 0.05]
    assert choose_cutoff(lambda cutoff: slope * cutoff, 0.05) == max(allowed)


def test_rate_rises_for_everyone_if_one_method_cannot_reach_it():
    shared, cutoffs = calibrate({"good": lambda c: 4 * c, "stuck": lambda c: 0.08 + c})
    assert shared == pytest.approx(0.0805)
    assert cutoffs == {"good": 0.02, "stuck": 0.0005}


def label(name, causes, fixes=(), form=None, strength=None):
    return {
        "id": name,
        "true_causes": list(causes),
        "acceptable_fixes": list(fixes),
        "form": form,
        "strength": strength,
    }


def test_scores_by_hand():
    labels = [
        label("a", ["shape"], ["spline"], "s_shape", 0.5),
        label("b", ["shape"], ["spline"], "s_shape", 1.0),
        label("c", ["time"]),
        label("d", []),
        label("e", []),
    ]
    answers = {
        "a": Answer("shape", "spline", ("shape", "spread")),
        "b": QUIET,  # finding nothing counts as wrong
        "c": Answer("time", "lagged_features", ("time",)),
        "d": Answer("collinearity", "drop_columns", ("collinearity",)),  # a limit counts too
        "e": QUIET,
    }
    table = score(answers, labels, dict.fromkeys(answers, 200))
    shares = {(row.case, row.score): (row.share, row.tables) for row in table.itertuples()}
    assert shares == {
        ("shape", "failed"): (0.0, 2),
        ("time", "failed"): (0.0, 1),
        ("none", "failed"): (0.0, 2),
        ("shape", "correct_cause"): (0.5, 2),
        ("shape", "correct_fix"): (0.5, 2),
        ("shape", "extra_findings"): (0.5, 2),
        ("time", "correct_cause"): (1.0, 1),
        ("time", "extra_findings"): (0.0, 1),
        ("none", "false_alarm"): (0.5, 2),
    }
    without = score(answers, labels, dict.fromkeys(answers, 200), score_fix=False)
    assert "correct_fix" not in set(without.score)


def test_a_failure_counts_against_the_method():
    labels = [label("a", ["shape"], ["spline"], "s_shape", 0.5), label("b", [])]
    answers = dict.fromkeys("ab", Answer.failed("it broke"))
    table = score(answers, labels, dict.fromkeys("ab", 200))
    assert {(row.case, row.score): row.share for row in table.itertuples()} == {
        ("shape", "failed"): 1.0,
        ("shape", "correct_cause"): 0.0,
        ("shape", "correct_fix"): 0.0,
        ("shape", "extra_findings"): 0.0,  # nothing was named
        ("none", "failed"): 1.0,
        ("none", "false_alarm"): 1.0,
    }


def test_forms_are_never_combined():
    labels = [
        label("a", ["shape"], ["spline"], "s_shape", 0.5),
        label("b", ["shape"], ["spline"], "s_shape", 1.0),
        label("c", ["shape"], ["interaction"], "product", 1.0),
    ]
    right = Answer("shape", "spline", ("shape",))
    answers, sizes = dict.fromkeys("abc", right), dict.fromkeys("abc", 200)
    fixes = score(answers, labels, sizes).query("score == 'correct_fix'")
    assert list(zip(fixes.form, fixes.share, fixes.tables, strict=True)) == [
        ("product", 0.0, 1),
        ("s_shape", 1.0, 2),
    ]
    split = score(answers, labels, sizes, by_strength=True).query("score == 'correct_fix'")
    assert list(zip(split.form, split.strength, strict=True)) == [
        ("product", 1.0),
        ("s_shape", 0.5),
        ("s_shape", 1.0),
    ]
    with pytest.raises(ValueError, match="needs its form"):
        score({"a": right}, [label("a", ["shape"], ["spline"])], {"a": 200})


def test_refuses_missing_answers():
    with pytest.raises(ValueError, match="exactly one answer"):
        score({}, [label("a", [])], {"a": 200})
