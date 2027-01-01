import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from statsmodels.stats.outliers_influence import OLSInfluence

from study_a.practice import make_table
from study_a.separate_tests import (
    Evidence,
    decide,
    find_evidence,
    independent_columns,
    studentised_residuals,
)


def evidence_for(table):
    return find_evidence(table.drop(columns=["time", "y"]), table["y"].to_numpy())


def test_cars_values_unverified():
    """UNVERIFIED: the two expected values were typed from memory, not copied from R output.

    To check them in R, with model <- lm(dist ~ speed, cars):
    lmtest::bptest(model) for spread, and shapiro.test(resid(model)) for normality.
    The linked-errors test (time) is not checked here.
    """
    speed = [4, 4, 7, 7, 8, 9, 10, 10, 10, 11, 11, 12, 12, 12, 12, 13, 13, 13, 13, 14, 14, 14, 14]
    speed += [15, 15, 15, 16, 16, 17, 17, 17, 18, 18, 18, 18, 19, 19, 19, 20, 20, 20, 20, 20]
    speed += [22, 23, 24, 24, 24, 24, 25]
    dist = [2, 10, 4, 22, 16, 10, 18, 26, 34, 17, 28, 14, 20, 24, 28, 26, 34, 34, 46, 26, 36, 60]
    dist += [80, 20, 26, 54, 32, 40, 32, 40, 50, 42, 56, 76, 84, 36, 46, 68, 32, 48, 52, 56, 64]
    dist += [66, 54, 70, 92, 93, 120, 85]
    found = find_evidence(pd.DataFrame({"speed": speed}), np.array(dist)).p_values
    assert found["spread"] == pytest.approx(0.07297, abs=1e-4)
    assert found["normality"] == pytest.approx(0.02152, abs=1e-4)


@pytest.mark.parametrize(
    ("case", "form", "strength"),
    [("shape", "hinge", 1.0), ("spread", "gradual", 0.8), ("time", "", 0.7)],
)
def test_finds_a_strong_problem(case, form, strength):
    table = make_table(np.random.default_rng(3), 1000, case, form, strength)
    answer = decide(evidence_for(table), 0.01)
    assert case in answer.findings


def test_smallest_p_value_is_the_cause_and_limits_come_last():
    evidence = Evidence({"shape": 0.01, "spread": 0.001, "time": 0.5}, ("collinearity",))
    answer = decide(evidence, 0.05)
    assert answer.cause == "spread"
    assert answer.fix == "weighted_least_squares"
    assert answer.findings == ("shape", "spread", "collinearity")
    assert decide(evidence, 0.0005).cause == "collinearity"


def test_ties_go_to_the_higher_row():
    assert decide(Evidence({"time": 0.0, "shape": 0.0}, ()), 0.05).cause == "shape"


def test_fast_residuals_match_statsmodels():
    table = make_table(np.random.default_rng(5), 60, "none")
    fitted = sm.OLS(table["y"], sm.add_constant(table[["x1", "x2", "x3", "x4"]])).fit()
    influence = OLSInfluence(fitted)
    fast = studentised_residuals(influence, fitted.df_resid)
    np.testing.assert_allclose(fast, influence.resid_studentized_external)


def test_quiet_table_has_no_answer():
    answer = decide(Evidence({"shape": 0.5}, ()), 0.05)
    assert (answer.cause, answer.fix, answer.findings) == (None, None, ())


def test_fixed_limits():
    rng = np.random.default_rng(4)
    x = rng.normal(size=(300, 2))
    inputs = pd.DataFrame({"x1": x[:, 0], "x2": x[:, 0] + 0.1 * x[:, 1]})
    y = x[:, 0] + rng.normal(size=300)
    assert "collinearity" in find_evidence(inputs, y).over_limit
    copied = inputs.assign(x3=2 * inputs.x1 + 1)
    assert independent_columns(copied) == ["x1", "x2"]
    assert "redundant_columns" in find_evidence(copied, y).over_limit
    far = pd.DataFrame({"x1": np.append(x[:, 0], 50.0)})
    assert "influence" in find_evidence(far, np.append(y, -50.0)).over_limit
