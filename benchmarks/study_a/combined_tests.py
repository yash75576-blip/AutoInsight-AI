"""Method 3: test groups of problems together, correct what is found, then test again.

Our own fixed rules, from docs/study-a-test-spec.md, which also says what changed after the practice
runs. Joint tests like these are recommended by McGuirk, Driscoll and Alwang (1993) and Spanos
(2018, section 5.1.1). This does not reproduce either.
"""

from dataclasses import dataclass
from itertools import combinations

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.regression.linear_model import RegressionResultsWrapper
from statsmodels.stats.diagnostic import het_breuschpagan

from study_a.separate_tests import (
    FIXES,
    MAX_SHAPIRO_ROWS,
    Answer,
    extreme_row_p_value,
    fixed_limits,
    independent_columns,
    valid,
)

ROWS_PER_PRODUCT = 20
FAR_OUT = 2  # standard deviations; the curve tests move values beyond this back to it
CURVE_FIXES = {"squares": "squared_terms", "cubes": "spline", "products": "interaction"}


@dataclass(frozen=True)
class AverageTest:
    """Step 1, run once: is anything missing from the average?"""

    p_value: float  # for everything tested together
    cause: str  # what to blame if that is below the cut-off
    fix: str


@dataclass(frozen=True)
class Evidence:
    """Results for every path the rules can take, so that each table is only tested once.

    `later[k]` holds the spread, influence and normality p-values after k corrections.
    """

    average: tuple[AverageTest, ...]
    later: tuple[dict[str, float], ...]
    over_limit: tuple[str, ...]


def find_evidence(inputs: pd.DataFrame, target: np.ndarray) -> Evidence:
    """`inputs` and `target` must be the development rows, in time order."""
    kept = independent_columns(inputs)
    x = inputs[kept].astype(float).reset_index(drop=True)
    x = (x - x.mean()) / x.std(ddof=0)
    y = pd.Series(np.asarray(target, dtype=float))
    # A far-out value has a huge cube, so one row could decide the test. The correction is real.
    tested_curves = curve_terms(x.clip(-FAR_OUT, FAR_OUT))
    real_curves = curve_terms(x)
    design = x
    model = fit(y, design)
    over_limit = fixed_limits(inputs, kept, model)

    average, later = [], [later_tests(model, x)]
    left = ["shape", "time"]
    while left:
        test = average_test(model.resid, design, tested_curves, left)
        average.append(test)
        left.remove(test.cause)
        if test.cause == "shape":
            design = pd.concat([design, *real_curves.values()], axis=1)
        else:
            previous = pd.concat([y.rename("y"), x], axis=1).shift(1).add_prefix("previous ")
            design = pd.concat([design, previous], axis=1).iloc[1:]
            y, x = y.iloc[1:], x.iloc[1:]
            tested_curves = {kind: terms.iloc[1:] for kind, terms in tested_curves.items()}
            real_curves = {kind: terms.iloc[1:] for kind, terms in real_curves.items()}
        design = design[independent_columns(design)]
        model = fit(y, design)
        later.append(later_tests(model, x))
    return Evidence(tuple(average), tuple(later), over_limit)


def decide(evidence: Evidence, cutoff: float) -> Answer:
    fixes: dict[str, str] = {}  # in the order the problems are named
    corrections = 0
    for test in evidence.average:
        if not valid(test.p_value, "joint") < cutoff:
            break
        fixes[test.cause] = test.fix
        corrections += 1
    later = evidence.later[corrections]
    if valid(later["spread"], "spread") < cutoff:
        fixes["spread"] = FIXES["spread"]
    else:
        last = [name for name in ("influence", "normality") if name in later]
        fired = [name for name in last if valid(later[name], name) < cutoff]
        fixes |= {name: FIXES[name] for name in sorted(fired, key=later.get)}
    for name in evidence.over_limit:
        fixes.setdefault(name, FIXES[name])
    findings = tuple(fixes)
    cause = findings[0] if findings else None
    return Answer(cause, fixes.get(cause), findings)


def curve_terms(x: pd.DataFrame) -> dict[str, pd.DataFrame]:
    pairs = list(combinations(x, 2))
    if len(x) < ROWS_PER_PRODUCT * len(pairs):
        pairs = []
    products = {f"{a} times {b}": x[a] * x[b] for a, b in pairs}
    return {
        "squares": (x**2).add_suffix(" squared"),
        "cubes": (x**3).add_suffix(" cubed"),
        "products": pd.DataFrame(products, index=x.index),
    }


def average_test(
    errors: pd.Series, design: pd.DataFrame, curves: dict[str, pd.DataFrame], left: list[str]
) -> AverageTest:
    groups = dict(curves) if "shape" in left else {}
    if "time" in left:
        groups["link"] = errors.shift(1).to_frame("previous error")
    # Only the previous error can be missing, and only in the first row.
    everything = pd.concat([design, *groups.values()], axis=1).dropna()
    everything = everything[independent_columns(everything)]
    fitted = fit(errors.loc[everything.index], everything, cov_type="HC3", use_t=True)

    def p_value(*kinds: str) -> float:
        names = {name for kind in kinds for name in groups[kind]}
        places = [place for place, name in enumerate(everything, start=1) if name in names]
        if not places:
            return 1.0
        return float(fitted.f_test(np.eye(len(fitted.params))[places]).pvalue)

    alone = {"shape": p_value(*curves)} if "shape" in left else {}
    if "time" in left:
        alone["time"] = p_value("link")
    cause = min(alone, key=alone.get)  # a tie goes to the first
    fix = FIXES["time"]
    if cause == "shape":
        by_kind = {kind: p_value(kind) for kind in curves}
        fix = CURVE_FIXES[min(by_kind, key=by_kind.get)]
    return AverageTest(p_value(*groups), cause, fix)


def later_tests(model: RegressionResultsWrapper, x: pd.DataFrame) -> dict[str, float]:
    """Steps 3 and 4, on whatever the model is by now."""
    terms = pd.concat([x, (x**2).add_suffix(" squared")], axis=1)
    exog = sm.add_constant(terms[independent_columns(terms)].to_numpy(), has_constant="add")
    p_values = {
        "spread": float(het_breuschpagan(model.resid.to_numpy(), exog)[1]),
        "influence": extreme_row_p_value(model),
    }
    if len(x) <= MAX_SHAPIRO_ROWS:
        p_values["normality"] = float(stats.shapiro(model.resid).pvalue)
    return p_values


def fit(y: pd.Series, design: pd.DataFrame, **options) -> RegressionResultsWrapper:
    return sm.OLS(y, sm.add_constant(design, has_constant="add")).fit(**options)
