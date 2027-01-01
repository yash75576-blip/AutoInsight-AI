"""Method 2: run each usual test alone, and blame the one with the smallest p-value.

It never asks if one problem set off another test. That is the weakness our engine tries to fix,
so this method has to be a fair version of what people normally do.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.regression.linear_model import RegressionResultsWrapper
from statsmodels.stats.diagnostic import acorr_breusch_godfrey, het_breuschpagan, linear_reset
from statsmodels.stats.outliers_influence import OLSInfluence

COOK_LIMIT = 0.5
VIF_LIMIT = 10
MAX_SHAPIRO_ROWS = 5000

# In the order of the spec. Ties go to the higher row.
FIXES = {
    "redundant_columns": "drop_columns",
    "shape": "squared_terms",
    "spread": "weighted_least_squares",
    "time": "lagged_features",
    "influence": "inspect_rows",
    "normality": "bootstrap_intervals",
    "collinearity": "drop_columns",
}


@dataclass(frozen=True)
class Answer:
    """What any method says about one table."""

    cause: str | None
    fix: str | None
    findings: tuple[str, ...]
    error: str | None = None  # why the method failed on this table, if it did

    @classmethod
    def failed(cls, error: str) -> "Answer":
        return cls(None, None, (), error)

    @property
    def alarm(self) -> bool:
        """Counts as a false alarm on a clean table. A failure does too."""
        return bool(self.findings) or self.error is not None


@dataclass(frozen=True)
class Evidence:
    """Test results for one table. They do not depend on the cut-off, so they are found once."""

    p_values: dict[str, float]
    over_limit: tuple[str, ...]  # alarms from fixed limits, which have no p-value


def find_evidence(inputs: pd.DataFrame, target: np.ndarray) -> Evidence:
    """`inputs` and `target` must be the development rows, in time order."""
    kept = independent_columns(inputs)
    exog = sm.add_constant(inputs[kept].to_numpy(dtype=float), has_constant="add")
    fitted = sm.OLS(np.asarray(target, dtype=float), exog).fit()
    p_values = {
        "shape": linear_reset(fitted, power=3, test_type="fitted", use_f=True).pvalue,
        "spread": het_breuschpagan(fitted.resid, exog)[1],  # Koenker's version by default
        "time": acorr_breusch_godfrey(fitted, nlags=1, result_object=False)[1],
        "influence": extreme_row_p_value(fitted),
    }
    if len(inputs) <= MAX_SHAPIRO_ROWS:
        p_values["normality"] = stats.shapiro(fitted.resid).pvalue
    p_values = {cause: float(p) for cause, p in p_values.items()}
    return Evidence(p_values, fixed_limits(inputs, kept, fitted))


def fixed_limits(
    inputs: pd.DataFrame, kept: list[str], fitted: RegressionResultsWrapper
) -> tuple[str, ...]:
    """Alarms that do not depend on the cut-off. Method 3 uses the same ones."""
    alarms = {
        "redundant_columns": len(kept) < inputs.shape[1],
        "influence": OLSInfluence(fitted).cooks_distance[0].max() > COOK_LIMIT,
        "collinearity": largest_vif(inputs[kept]) > VIF_LIMIT,
    }
    return tuple(name for name, alarm in alarms.items() if alarm)


def extreme_row_p_value(fitted: RegressionResultsWrapper) -> float:
    """Is the largest error too big to be chance, given how many rows there are?"""
    largest = np.abs(studentised_residuals(OLSInfluence(fitted), fitted.df_resid)).max()
    p_value = 2 * len(fitted.resid) * stats.t.sf(largest, fitted.df_resid - 1)
    return float(np.minimum(p_value, 1.0))  # unlike min(), this keeps a missing value missing


def studentised_residuals(influence: OLSInfluence, spare_rows: float) -> np.ndarray:
    """Each error compared with the noise of all the other rows.

    statsmodels has this too, but it refits the model once per row, which is very slow.
    """
    internal = influence.resid_studentized_internal
    return internal * np.sqrt((spare_rows - 1) / (spare_rows - internal**2))


def decide(evidence: Evidence, cutoff: float) -> Answer:
    fired = {cause: p for cause, p in evidence.p_values.items() if valid(p, cause) < cutoff}
    findings = tuple(cause for cause in FIXES if cause in fired or cause in evidence.over_limit)
    if fired:
        cause = min((name for name in FIXES if name in fired), key=fired.get)
    else:
        cause = findings[0] if findings else None
    return Answer(cause, FIXES.get(cause), findings)


def valid(p_value: float, test: str) -> float:
    """A missing p-value is never below a cut-off, so without this it would look like no problem."""
    if np.isnan(p_value):
        raise ValueError(f"The {test} p-value is not a number")
    return p_value


def independent_columns(inputs: pd.DataFrame) -> list[str]:
    """Keep each column that the columns before it do not determine exactly."""
    kept: list[str] = []
    basis = np.ones((len(inputs), 1))
    for name in inputs:
        values = inputs[name].to_numpy(dtype=float)
        rest = values - basis @ np.linalg.lstsq(basis, values, rcond=None)[0]
        if np.linalg.norm(rest) > 1e-8 * max(np.linalg.norm(values), 1e-300):
            kept.append(name)
            basis = np.column_stack([basis, values])
    return kept


def largest_vif(inputs: pd.DataFrame) -> float:
    if inputs.shape[1] < 2:
        return 1.0
    return float(np.diag(np.linalg.inv(np.corrcoef(inputs.to_numpy(dtype=float).T))).max())
