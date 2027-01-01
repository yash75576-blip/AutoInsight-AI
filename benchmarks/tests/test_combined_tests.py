import numpy as np
import pandas as pd
import pytest
from scipy import stats

from study_a.combined_tests import AverageTest, Evidence, curve_terms, decide, find_evidence
from study_a.practice import make_table
from study_a.scoring import CUTOFFS

QUIET = {"spread": 0.5, "influence": 0.5, "normality": 0.5}


def split(table):
    return table.drop(columns=["time", "y"]), table["y"].to_numpy()


@pytest.mark.parametrize(
    ("rows", "case", "form", "strength", "fix"),
    [
        (1000, "shape", "hinge", 1.0, "squared_terms"),
        (1000, "shape", "s_shape", 1.0, "spline"),
        (1000, "shape", "product", 1.0, "interaction"),
        (200, "shape", "product", 1.0, "interaction"),
        (1000, "spread", "gradual", 0.8, "weighted_least_squares"),
        (1000, "time", "", 0.7, "lagged_features"),
    ],
)
def test_names_a_strong_problem_and_its_fix(rows, case, form, strength, fix):
    table = make_table(np.random.default_rng(6), rows, case, form, strength)
    answer = decide(find_evidence(*split(table)), 0.001)
    assert (answer.cause, answer.fix) == (case, fix)  # extra findings are scored separately


def test_finds_two_problems_and_corrects_both():
    table = make_table(np.random.default_rng(7), 1000, "time", "", 0.7)
    table["y"] += 1.5 * table.x1 * table.x2
    answer = decide(find_evidence(*split(table)), 0.001)
    assert set(answer.findings) == {"shape", "time"}


def test_joint_test_matches_a_calculation_by_hand():
    """The HC3 test of every curve and link term, written out with NumPy alone."""
    inputs, y = split(make_table(np.random.default_rng(8), 150, "time", "", 0.2))
    x = ((inputs - inputs.mean()) / inputs.std(ddof=0)).to_numpy()
    line = np.column_stack([np.ones(150), x])
    errors = y - line @ np.linalg.lstsq(line, y, rcond=None)[0]
    near = np.clip(x, -2, 2)  # pulled in for the curve terms only
    products = [near[:, a] * near[:, b] for a in range(4) for b in range(a + 1, 4)]
    full = np.column_stack([line, near**2, near**3, *products])[1:]
    full = np.column_stack([full, errors[:-1]])  # row 1 has no previous error
    inverse = np.linalg.inv(full.T @ full)
    beta = inverse @ full.T @ errors[1:]
    leverage = np.einsum("ij,jk,ik->i", full, inverse, full)
    weights = ((errors[1:] - full @ beta) / (1 - leverage)) ** 2
    covariance = inverse @ (full.T * weights) @ full @ inverse
    tested = slice(5, None)
    count = full.shape[1] - 5
    wald = beta[tested] @ np.linalg.solve(covariance[tested, tested], beta[tested])
    expected = stats.f.sf(wald / count, count, 149 - full.shape[1])
    assert find_evidence(inputs, y).average[0].p_value == pytest.approx(expected, rel=1e-6)


def test_a_curve_is_corrected_with_the_real_values():
    """The later tests must see the errors of a model with the real squares, cubes and products."""
    inputs, y = split(make_table(np.random.default_rng(14), 400, "shape", "hinge", 1.0))
    found = find_evidence(inputs, y)
    assert found.average[0].cause == "shape"
    x = ((inputs - inputs.mean()) / inputs.std(ddof=0)).to_numpy()
    products = [x[:, a] * x[:, b] for a in range(4) for b in range(a + 1, 4)]
    model = np.column_stack([np.ones(400), x, x**2, x**3, *products])
    errors = y - model @ np.linalg.lstsq(model, y, rcond=None)[0]
    assert found.later[1]["normality"] == pytest.approx(stats.shapiro(errors).pvalue, rel=1e-6)


def test_products_need_20_rows_each():
    x = pd.DataFrame(np.random.default_rng(9).normal(size=(120, 4)))
    assert curve_terms(x)["products"].shape == (120, 6)
    assert curve_terms(x.iloc[:119])["products"].shape == (119, 0)


def test_yes_no_and_copied_inputs_do_not_break_it():
    inputs, y = split(make_table(np.random.default_rng(10), 300, "none"))
    inputs["x2"] = (inputs.x2 > 0).astype(float)  # its square and cube add nothing
    inputs["x5"] = 2 * inputs.x1 + 1
    answer = decide(find_evidence(inputs, y), 0.0005)
    assert answer.findings == ("redundant_columns",)


def evidence(first, second, later=(QUIET, QUIET, QUIET), limits=()):
    steps = (AverageTest(first, "time", "lagged_features"), AverageTest(second, "shape", "spline"))
    return Evidence(steps, later, limits)


def test_first_problem_named_is_the_cause():
    answer = decide(evidence(0.01, 0.0001), 0.05)
    assert (answer.cause, answer.fix) == ("time", "lagged_features")
    assert answer.findings == ("time", "shape")
    # A quiet first step stops the search, however small the second p-value is.
    assert decide(evidence(0.06, 0.0001), 0.05).findings == ()


def test_later_steps_use_the_corrected_model():
    uneven = QUIET | {"spread": 0.001, "normality": 0.001}
    later = (uneven, QUIET, QUIET)
    assert decide(evidence(0.01, 0.5, later), 0.05).findings == ("time",)
    # Uneven noise stops the last step, because it would upset those tests.
    assert decide(evidence(0.5, 0.5, later), 0.05).findings == ("spread",)


def test_last_step_and_limits():
    both = QUIET | {"influence": 0.01, "normality": 0.001}
    answer = decide(evidence(0.5, 0.5, (both, QUIET, QUIET), ("influence", "collinearity")), 0.05)
    assert answer.findings == ("normality", "influence", "collinearity")
    only_limit = decide(evidence(0.5, 0.5, limits=("collinearity",)), 0.05)
    assert (only_limit.cause, only_limit.fix) == ("collinearity", "drop_columns")


def test_a_larger_cutoff_never_silences_a_table():
    """The search for the cut-off relies on this."""
    rng = np.random.default_rng(11)
    for _ in range(40):
        found = find_evidence(*split(make_table(rng, 100, "none")))
        alarms = [bool(decide(found, cutoff).findings) for cutoff in CUTOFFS]
        assert alarms == sorted(alarms)
