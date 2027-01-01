"""Find what is wrong with a regression, name the cause, apply a fix and test again.

One problem can set off several tests. A curve, for example, also makes the errors look uneven.
So the checks run in a fixed order, and each later check runs twice: on the original model, and
again after the earlier problems are fixed. An alarm that disappears was only a symptom.
"""

from dataclasses import asdict, dataclass, field, replace
from itertools import combinations
from typing import Literal

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.diagnostic import acorr_breusch_godfrey, het_breuschpagan
from statsmodels.stats.stattools import durbin_watson

from autoinsight.engine.errors import DatasetError
from autoinsight.engine.linear import (
    Design,
    added_column_tests,
    build_design,
    cross_validated_error,
    fits_exactly,
    influence,
    redundant_columns,
    robust_covariance,
)
from autoinsight.engine.training import Experiment

ALPHA = 0.05  # the false-alarm rate each check aims for, unless the caller asks for another
ROWS_PER_COLUMN = 5  # fewer than this and the tests cannot be trusted
HIGH_VIF = 10
MAX_NUMBERS_FOR_PRODUCTS = 20
MAX_SHAPIRO_ROWS = 5000  # SciPy warns that its p-value may be wrong above this
RESAMPLES = 200
FAR_OUT = 2  # standard deviations; the curve tests move values beyond this back to it

Severity = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class Test:
    name: str
    statistic: float
    p_value: float | None


@dataclass
class Remedy:
    name: str
    description: str
    retest: list[Test] = field(default_factory=list)
    solved: bool | None = None  # None when the same test cannot judge this fix
    effect: str = ""


@dataclass
class Finding:
    check: str
    step: int
    message: str
    tests: list[Test]
    severity: Severity
    severity_measure: str
    severity_value: float | None  # None when the change is too large to measure
    affects: list[str]
    columns: list[str]
    remedies: list[Remedy]  # the first is the recommended one
    rows: list[int] = field(default_factory=list)
    provisional: bool = False  # an earlier problem could not be fixed, so treat with care


@dataclass
class Diagnosis:
    rows: int
    columns: int
    root_cause: str | None  # the check to deal with first
    findings: list[Finding]
    symptoms: list[dict]  # alarms that disappear once their cause is fixed
    checks: list[dict]  # every check that ran or was skipped, including the quiet ones
    note: str = (
        "These checks describe a linear regression fitted to the development rows. "
        "They do not describe the random forest or LightGBM models."
    )

    def to_dict(self) -> dict:
        return asdict(self)


def diagnose(experiment: Experiment, *, alpha: float = ALPHA) -> Diagnosis:
    """Uses development rows only. The test set stays locked.

    `alpha` is the false-alarm rate of each check. Several checks run, so the chance that at least
    one fires on clean data is higher. Lower `alpha` to compare methods at the same overall rate.
    """
    if experiment.task != "regression":
        raise DatasetError("not_regression", "These checks are only available for regression.")
    rows = experiment.split.development
    ordered = experiment.times is not None
    if ordered:
        rows = rows[np.argsort(experiment.times.iloc[rows].to_numpy(), kind="stable")]
    design = build_design(experiment.features.iloc[rows], experiment.target[rows])
    steps = bool(ordered and experiment.times.iloc[rows].is_unique)
    return diagnose_design(
        design, rows, ordered=steps, shared_times=ordered and not steps, alpha=alpha
    )


def diagnose_design(
    design: Design,
    rows: np.ndarray | None = None,
    *,
    ordered: bool = False,
    shared_times: bool = False,
    alpha: float = ALPHA,
) -> Diagnosis:
    rows = np.arange(len(design.y)) if rows is None else rows
    findings: list[Finding] = []
    symptoms: list[dict] = []
    checks: list[dict] = []

    def record(check: str, step: int, tests: list[Test], skipped: str | None = None) -> None:
        result = {"check": check, "step": step, "tests": [asdict(test) for test in tests]}
        checks.append({**result, "skipped": skipped})

    # Step 1. Can the model be fitted at all?
    redundant = redundant_columns(design)
    record("redundant_columns", 1, [Test("Redundant columns", len(redundant), None)])
    if redundant:
        findings.append(_redundant_finding(design, redundant))
        design = design.drop(redundant)
    needed = ROWS_PER_COLUMN * (design.X.shape[1] + 1)
    if design.X.empty or len(design.y) < needed:
        raise DatasetError(
            "too_few_rows_for_checks",
            f"These checks need at least {needed} rows for {design.X.shape[1]} columns, "
            f"but there are {len(design.y)}.",
        )
    if fits_exactly(design):
        raise DatasetError(
            "perfect_fit",
            "The columns determine the target exactly, so there are no errors to check. "
            "Look for a column that was calculated from the target.",
        )

    # A handful of rows can bend the line and set off every other test, so look for them first.
    suspects = influential_rows(design, alpha)
    trimmed = _without(design, suspects)

    # Step 2. Is the relationship a straight line?
    shape = shape_tests(design)
    record("shape", 2, shape)
    current, shape_fixed = design, True
    if _alarm(shape, alpha):
        if suspects.any() and not _alarm(shape_tests(trimmed), alpha):
            symptoms.append(_symptom("shape", "influence", shape))
        else:
            finding, current = _fix_shape(design, shape, alpha)
            findings.append(finding)
            shape_fixed = bool(finding.remedies[0].solved)
            # The rows that looked extreme beside a straight line may fit the curve.
            suspects = influential_rows(current, alpha)
            trimmed = _without(current, suspects)

    # Step 3. Is the noise even?
    before = spread_tests(design)
    record("spread", 3, before)
    after = before if current is design else spread_tests(current)
    steady = current
    if _alarm(after, alpha):
        if suspects.any() and not _alarm(spread_tests(trimmed), alpha):
            symptoms.append(_symptom("spread", "influence", before))
        else:
            finding, steady = _fix_spread(current, after, alpha)
            finding.provisional = not shape_fixed
            findings.append(finding)
            # Large errors are normal where the noise is large, so judge the rows again.
            suspects = influential_rows(steady, alpha)
    elif _alarm(before, alpha):
        symptoms.append(_symptom("spread", "shape", before))

    # Step 4. Are errors linked over time?
    if ordered:
        before = time_tests(design)
        record("time", 4, before)
        after = before if current is design else time_tests(current)
        if (
            _alarm(after, alpha)
            and suspects.any()
            and not _alarm(time_tests(_without(current, suspects)), alpha)
        ):
            symptoms.append(_symptom("time", "influence", before))
        elif _alarm(after, alpha):
            finding = _fix_time(current, after, alpha)
            finding.provisional = not shape_fixed
            findings.append(finding)
        elif _alarm(before, alpha):
            symptoms.append(_symptom("time", "shape", before))
    else:
        reason = (
            "Several rows share the same time, so there is no single order to check."
            if shared_times
            else "No time order was declared."
        )
        record("time", 4, [], reason)

    # Step 5. Do a few rows control the result?
    record("influence", 5, [Test("Rows that move the result", int(suspects.sum()), None)])
    if suspects.any():
        findings.append(_influence_finding(steady, suspects, rows, alpha))

    # Step 6. Are the errors roughly normal?
    if len(design.y) > MAX_SHAPIRO_ROWS:
        record("normality", 6, [], "With this many rows, the shape of the errors matters little.")
    else:
        before = normality_tests(design)
        record("normality", 6, before)
        clean = _without(steady, suspects)
        after = before if clean is design else normality_tests(clean)
        if _alarm(after, alpha):
            finding = _normality_finding(clean, after)
            finding.provisional = not shape_fixed
            findings.append(finding)
        elif _alarm(before, alpha):
            cause = next((f.check for f in findings if f.step > 1), "influence")
            symptoms.append(_symptom("normality", cause, before))

    # Step 7. Do features repeat each other?
    vifs = variance_inflation(design)
    worst = max(vifs.values(), default=1.0)
    exog = np.column_stack([np.ones(len(design.y)), design.X.to_numpy()])
    exog = exog / np.linalg.norm(exog, axis=0)
    tests = [
        Test("Largest VIF", worst, None),
        Test("Condition number", float(np.linalg.cond(exog)), None),
    ]
    record("collinearity", 7, tests)
    if worst > HIGH_VIF:
        findings.append(_collinearity_finding(design, vifs, tests))

    return Diagnosis(
        rows=len(design.y),
        columns=design.X.shape[1],
        root_cause=_root_cause(findings, symptoms),
        findings=findings,
        symptoms=symptoms,
        checks=checks,
    )


def _root_cause(findings: list[Finding], symptoms: list[dict]) -> str | None:
    """A problem that explains other alarms comes first, then follow the order of the checks."""
    explains = {symptom["caused_by"] for symptom in symptoms}
    ranked = sorted(
        findings,
        key=lambda finding: (
            finding.check not in explains,
            finding.check == "normality",  # a weak clue that other problems often cause
            finding.step,
        ),
    )
    return ranked[0].check if ranked else None


# The tests


def shape_tests(design: Design) -> list[Test]:
    """Three views of a curve, all with standard errors that allow for uneven noise.

    RESET looks for a curve along the prediction, which includes columns that work together. It can
    miss a curve in one column, such as a U shape, because the straight line through a U is flat.
    So each column's square and cube are tried too, and then each pair of columns multiplied.

    Squares and cubes of a few far-out values are huge, so those rows alone could set off an alarm.
    The tests therefore pull far-out values in first. The fixes use the real values.
    """
    if fits_exactly(design):
        return []
    guess = design.fit().fittedvalues
    tests = []
    if np.ptp(guess) > 1e-9:
        guess = _pull_in(guess)
        statistic, p_value = added_column_tests(design, [np.column_stack([guess**2, guess**3])])[0]
        tests.append(Test("Ramsey RESET", statistic, p_value))
    tests += _clearest("Curve in one column", _curve_tests(design))
    if len(design.numeric) <= MAX_NUMBERS_FOR_PRODUCTS:
        tests += _clearest("Product of two columns", _product_tests(design))
    return tests


def _pull_in(values: np.ndarray) -> np.ndarray:
    return np.clip((values - values.mean()) / values.std(), -FAR_OUT, FAR_OUT)


def _pulled_in(design: Design) -> dict[str, np.ndarray]:
    return {
        name: _pull_in(design.X[name].to_numpy())
        for name in design.numeric
        if np.ptp(design.X[name]) > 1e-9  # leaving rows out can make a column constant
    }


def _clearest(name: str, results: dict[str, tuple[float, float]]) -> list[Test]:
    """The strongest of several tries. Its p-value is multiplied by the number of tries."""
    if not results:
        return []
    statistic, p_value = min(results.values(), key=lambda result: result[1])
    return [Test(name, statistic, min(1.0, p_value * len(results)))]


def _curve_tests(design: Design) -> dict[str, tuple[float, float]]:
    """For each number, its square and cube together. A square can't see an S shape."""
    curves = {
        name: np.column_stack([values**2, values**3])
        for name, values in _pulled_in(design).items()
        if design.X[name].nunique() > 2
    }
    return dict(zip(curves, added_column_tests(design, list(curves.values())), strict=True))


def _product_tests(design: Design) -> dict[str, tuple[float, float]]:
    values = _pulled_in(design)
    products = {
        f"{first} x {second}": values[first] * values[second]
        for first, second in combinations(values, 2)
        if f"{first} x {second}" not in design.X
    }
    return dict(zip(products, added_column_tests(design, list(products.values())), strict=True))


def spread_tests(design: Design) -> list[Test]:
    """Breusch-Pagan, and the same test with squares added.

    Breusch-Pagan finds noise that grows with a column. It misses noise that is large at both
    ends, which the squares catch. This is White's test without the products of columns, whose
    number grows so fast that the full test needs far more rows.
    """
    if fits_exactly(design):
        return []
    fitted = design.fit()
    tests = []
    wider = design.extend(_squares(design))
    for name, version in (("Breusch-Pagan", design), ("White (squares only)", wider)):
        if tests and version.X.shape[1] == design.X.shape[1]:
            continue  # no squares to add
        columns = np.column_stack([np.ones(len(design.y)), version.X.to_numpy()])
        statistic, p_value, *_ = het_breuschpagan(fitted.resid, columns)
        tests.append(Test(name, float(statistic), float(p_value)))
    return tests


def time_tests(design: Design) -> list[Test]:
    fitted = design.fit()
    if fits_exactly(design):
        return []
    _, _, statistic, p_value = acorr_breusch_godfrey(fitted, nlags=1, result_object=False)
    return [
        Test("Breusch-Godfrey", float(statistic), float(p_value)),
        Test("Durbin-Watson", float(durbin_watson(fitted.resid)), None),
    ]


def normality_tests(design: Design) -> list[Test]:
    if fits_exactly(design):
        return []
    result = stats.shapiro(design.fit().resid)
    return [Test("Shapiro-Wilk", float(result.statistic), float(result.pvalue))]


def influential_rows(design: Design, alpha: float = ALPHA) -> np.ndarray:
    """Mark rows that are extreme and that also move the answer.

    A row is a candidate if its error is too large to be chance, allowing for the number of rows,
    or if its Cook's distance is above 0.5. Candidates count only if leaving them out moves a
    coefficient by more than two standard errors.
    """
    if fits_exactly(design):
        return np.zeros(len(design.y), dtype=bool)
    fitted = design.fit()
    measures = influence(fitted)
    n, count = len(design.y), len(fitted.params)
    p_values = 2 * stats.t.sf(np.abs(measures.outside_residual), n - count - 1)
    marked = (p_values * n < alpha) | (measures.cooks_distance > 0.5)
    nobody = np.zeros(n, dtype=bool)
    if not marked.any() or marked.sum() > max(3, 0.02 * n):
        return nobody  # many extreme rows are a pattern, not a few odd rows
    return marked if _largest_shift(design, marked) > 2 else nobody


def variance_inflation(design: Design) -> dict[str, float]:
    """How much overlap with other columns inflates the uncertainty of each one.

    A category is several yes/no columns, so it gets one generalised VIF for the whole group,
    rescaled to be comparable with the VIF of a single number.
    """
    groups = pd.Series(design.groups)[list(design.X)]
    if groups.nunique() < 2:
        return dict.fromkeys(groups.unique(), 1.0)
    correlation = np.corrcoef(design.X.to_numpy(), rowvar=False)

    def log_determinant(mask: np.ndarray) -> float:
        return np.linalg.slogdet(correlation[np.ix_(mask, mask)])[1]

    everything = log_determinant(np.ones(len(groups), dtype=bool))
    result = {}
    for group in groups.unique():
        own = (groups == group).to_numpy()
        generalised = log_determinant(own) + log_determinant(~own) - everything
        result[group] = float(np.exp(min(generalised / own.sum(), 700)))
    return result


# The findings and their fixes


def _redundant_finding(design: Design, redundant: list[str]) -> Finding:
    left = redundant_columns(design.drop(redundant))
    return Finding(
        check="redundant_columns",
        step=1,
        message=f"{_names(redundant)} can be worked out exactly from the other columns.",
        tests=[Test("Redundant columns", len(redundant), None)],
        severity="high",
        severity_measure="Redundant columns",
        severity_value=len(redundant),
        affects=["coefficients", "standard errors"],
        columns=redundant,
        remedies=[
            Remedy(
                "drop_columns",
                f"Leave out {_names(redundant)}. No information is lost.",
                [Test("Redundant columns", len(left), None)],
                not left,
            )
        ],
    )


def _fix_shape(design: Design, tests: list[Test], alpha: float) -> tuple[Finding, Design]:
    """Try a few curves and keep the one that predicts unseen rows best."""
    before = cross_validated_error(design)
    names = _curved_columns(design, alpha)
    options: list[tuple[float, Remedy, Design]] = []

    def consider(name: str, description: str, changed: Design, log_target: bool = False) -> None:
        if redundant_columns(changed):
            return  # the new columns repeat ones already there
        error = cross_validated_error(
            replace(changed, y=design.y) if log_target else changed, log_target=log_target
        )
        retest = shape_tests(changed)
        remedy = Remedy(name, description, retest, not _alarm(retest, alpha))
        change = 100 * (error / before - 1)
        remedy.effect = f"Prediction error on unseen rows changes by {change:+.1f}%."
        options.append((error, remedy, changed))

    if names:
        with_squares = design.add(
            {f"{name} squared": design.X[name].to_numpy() ** 2 for name in names},
            {f"{name} squared": name for name in names},
        )
        consider("squared_terms", f"Add a squared term for {_names(names)}.", with_squares)
        knots = {}
        for name in names:
            knots |= _spline(design, name)
        bent = with_squares.add(knots, {knot: knot.split(" bend at ")[0] for knot in knots})
        consider("spline", f"Use a flexible curve (a spline) for {_names(names)}.", bent)
    if (design.y > 0).all():
        logged = replace(design, y=np.log(design.y))
        consider("log_target", "Predict the logarithm of the target.", logged, log_target=True)
    products = _strongest_product(design)
    if products:
        name = next(iter(products))
        consider(
            "interaction",
            f"Add {name}, because the effect of one depends on the other.",
            design.add(products, {name: name}),
        )

    # A fix that passes the re-test beats one that does not. After that, prefer simpler ones:
    # a more complex curve must predict at least 1% better to be chosen.
    simple_first = {"log_target": 0, "squared_terms": 0, "interaction": 0, "spline": 1}
    options.sort(
        key=lambda option: (not option[1].solved, option[0] * _extra(option, simple_first))
    )
    gain = max(0.0, 1 - options[0][0] / before) if options else 0.0
    remedies = [option[1] for option in options] or [
        Remedy("inspect_plot", "Look at the residual plot. No simple curve could be tried.")
    ]
    finding = Finding(
        check="shape",
        step=2,
        message="The relationship is not a straight line"
        + (f". The curve is clearest in {_names(names)}." if names else "."),
        tests=tests,
        severity=_level(gain, 0.02, 0.10),
        severity_measure="Drop in prediction error when a curve is allowed",
        severity_value=gain,
        affects=["predictions", "coefficients", "standard errors"],
        columns=names,
        remedies=remedies,
    )
    return finding, options[0][2] if options else design


def _extra(option, simple_first: dict[str, int]) -> float:
    return 1 + 0.01 * simple_first[option[1].name]


def _fix_spread(design: Design, tests: list[Test], alpha: float) -> tuple[Finding, Design]:
    fitted = design.fit()
    robust = np.sqrt(np.diag(robust_covariance(fitted)))
    change = np.abs(robust[1:] / fitted.bse[1:] - 1)
    largest = float(change.max())
    remedies = [
        Remedy(
            "robust_standard_errors",
            "Use robust standard errors (HC3). The predictions stay the same.",
            effect=f"Standard errors change by up to {100 * largest:.0f}%. The noise itself stays "
            "uneven, so running the same test again would not show whether this worked.",
        )
    ]

    # Weight each row by how precise it looks, then check if the weighted noise is even.
    helper = np.column_stack([np.ones(len(design.y)), design.X.to_numpy()])
    helper = np.column_stack([helper, *_squares(design).values()])
    log_squares = np.log(np.maximum(fitted.resid**2, 1e-12 * np.mean(fitted.resid**2)))
    guess = helper @ np.linalg.lstsq(helper, log_squares, rcond=None)[0]
    guess = np.clip(guess, *np.quantile(guess, [0.01, 0.99]))
    weights = np.exp(-guess)
    weighted = replace(design, weights=weights / weights.mean())
    retest = spread_tests(weighted)
    remedies.append(
        Remedy(
            "weighted_least_squares",
            "Give noisy rows less weight (weighted least squares).",
            retest,
            not _alarm(retest, alpha),
        )
    )
    if design.weights is None and (design.y > 0).all():
        logged = replace(design, y=np.log(design.y))
        retest = spread_tests(logged)
        if not _alarm(retest, alpha) and not _alarm(shape_tests(logged), alpha):
            remedies.append(
                Remedy("log_target", "Predict the logarithm of the target.", retest, True)
            )
    finding = Finding(
        check="spread",
        step=3,
        message="The errors are larger for some rows than others, and the columns predict which.",
        tests=tests,
        severity=_level(largest, 0.10, 0.30),
        severity_measure="Largest change in a standard error when uneven noise is allowed",
        severity_value=largest,
        affects=["standard errors"],
        columns=[],
        remedies=remedies,
    )
    return finding, weighted


def _fix_time(design: Design, tests: list[Test], alpha: float) -> Finding:
    residuals = design.fit().resid
    link = float(np.corrcoef(residuals[1:], residuals[:-1])[0, 1])
    # If each error carries over part of the last one, then adding the previous target and the
    # previous inputs removes the link completely.
    lagged = {f"previous {name}": design.X[name].to_numpy()[:-1] for name in design.X}
    lagged["previous target"] = design.y[:-1]
    later = design.take(np.arange(1, len(design.y)))
    later = later.add(lagged, {name: name for name in lagged})
    later = later.drop(redundant_columns(later))
    retest = time_tests(later)
    return Finding(
        check="time",
        step=4,
        message="Each error is linked to the one before it, so the rows are not independent.",
        tests=tests,
        severity=_level(abs(link), 0.10, 0.30),
        severity_measure="Correlation between an error and the previous one",
        severity_value=link,
        affects=["standard errors", "predictions"],
        columns=[],
        remedies=[
            Remedy(
                "lagged_features",
                "Add the previous target and previous inputs, if they are known when predicting. "
                "Score the model with a time-ordered split.",
                retest,
                not _alarm(retest, alpha),
            )
        ],
    )


def _influence_finding(
    design: Design, marked: np.ndarray, rows: np.ndarray, alpha: float
) -> Finding:
    shift = _largest_shift(design, marked)
    measures = influence(design.fit())
    left = influential_rows(_without(design, marked), alpha)
    count = int(marked.sum())
    return Finding(
        check="influence",
        step=5,
        message=f"{count} row{'s' if count > 1 else ''} out of {len(marked)} "
        + (
            f"move{'' if count > 1 else 's'} a coefficient by {shift:.1f} standard errors."
            if np.isfinite(shift)
            else "decide the result. Without them, a column never changes or the fit is exact."
        ),
        tests=[
            Test("Largest Cook's distance", float(measures.cooks_distance.max()), None),
            Test("Largest leverage", float(measures.leverage.max()), None),
            Test("Largest DFFITS", float(np.abs(measures.dffits).max()), None),
        ],
        severity=_level(shift, 3, 6),
        severity_measure="Largest change in a coefficient without these rows, in standard errors",
        severity_value=shift if np.isfinite(shift) else None,
        affects=["coefficients", "predictions"],
        columns=[],
        rows=[int(row) for row in rows[marked]],
        remedies=[
            Remedy(
                "inspect_rows",
                "Check these rows for mistakes. Correct them if they are wrong, and keep them if "
                "they are real. They are never deleted automatically.",
                [Test("Rows that move the result", int(left.sum()), None)],
                not left.any(),
                "The re-test shows the result without these rows, for comparison only.",
            )
        ],
    )


def _normality_finding(design: Design, tests: list[Test]) -> Finding:
    fitted = design.fit()
    n = len(design.y)
    draws = _resampled_coefficients(design)[:, 1:]
    low, high = np.quantile(draws, [0.025, 0.975], axis=0)
    classical = np.diff(fitted.conf_int()[1:], axis=1)[:, 0]
    change = float(np.abs((high - low) / classical - 1).max())
    tails = float(stats.kurtosis(fitted.resid))
    return Finding(
        check="normality",
        step=6,
        message="The errors do not follow a normal curve. "
        + (
            "With this few rows, intervals may be wrong."
            if n < 100
            else "This matters little here."
        ),
        tests=tests,
        severity="medium" if n < 100 else "low",
        severity_measure="Tail weight of the errors (0 is normal)",
        severity_value=tails,
        affects=["standard errors", "prediction intervals"],
        columns=[],
        remedies=[
            Remedy(
                "bootstrap_intervals",
                "Use bootstrap intervals, which do not assume a normal curve.",
                effect=f"Interval widths change by up to {100 * change:.0f}%.",
            )
        ],
    )


def _collinearity_finding(design: Design, vifs: dict[str, float], tests: list[Test]) -> Finding:
    involved = [name for name, value in vifs.items() if value > HIGH_VIF]
    positions = [number for number, name in enumerate(design.X) if design.groups[name] in involved]
    signs = np.sign(_resampled_coefficients(design)[:, 1:][:, positions])
    usual = np.sign(design.fit().params[1:][positions])
    flips = float((signs != usual).mean(axis=0).max())

    # Drop one column at a time, always the one that overlaps most, until none overlaps much.
    smaller, dropped, left = design, [], vifs
    while max(left.values(), default=1.0) > HIGH_VIF:
        worst = max(left, key=left.get)
        dropped.append(worst)
        smaller = smaller.drop([name for name in smaller.X if smaller.groups[name] == worst])
        left = variance_inflation(smaller)
    change = 100 * (cross_validated_error(smaller) / cross_validated_error(design) - 1)
    return Finding(
        check="collinearity",
        step=7,
        message=f"{_names(involved)} overlap so much that their separate effects are unclear.",
        tests=tests,
        severity=_level(flips, 0.05, 0.20),
        severity_measure="How often a coefficient changes sign when rows are resampled",
        severity_value=flips,
        affects=["coefficients", "standard errors"],
        columns=involved,
        remedies=[
            Remedy(
                "drop_columns",
                f"If you need to interpret the effects, leave out {_names(dropped)} or combine "
                "the overlapping columns. If you only need predictions, you can ignore this.",
                [Test("Largest VIF", max(left.values(), default=1.0), None)],
                True,
                f"Prediction error on unseen rows changes by {change:+.1f}%.",
            ),
            Remedy("ridge", "Use Ridge regression, which shares the effect between them."),
        ],
    )


# Helpers


def _alarm(tests: list[Test], alpha: float = ALPHA) -> bool:
    """Running two tests doubles the chance of a false alarm, so each gets half the allowance."""
    p_values = [test.p_value for test in tests if test.p_value is not None]
    return bool(p_values) and min(p_values) * len(p_values) < alpha


def _symptom(check: str, cause: str, tests: list[Test]) -> dict:
    return {
        "check": check,
        "caused_by": cause,
        "tests": [asdict(test) for test in tests],
        "message": f"The {check} alarm disappears once the {cause} problem is dealt with.",
    }


def _level(value: float, medium: float, high: float) -> Severity:
    return "high" if value >= high else "medium" if value >= medium else "low"


def _names(names: list[str], most: int = 4) -> str:
    shown = list(names[:most])
    if len(names) > most:
        shown.append(f"{len(names) - most} more")
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def _squares(design: Design) -> dict[str, np.ndarray]:
    """The next power of each number: its square, or its cube if the square is already there.

    A square says nothing new for a column with only two different values.
    """
    powers = {}
    for name in design.numeric:
        values = design.X[name]
        if values.nunique() <= 2:
            continue
        if f"{name} squared" in design.X:
            powers[f"{name} cubed"] = values.to_numpy() ** 3
        else:
            powers[f"{name} squared"] = values.to_numpy() ** 2
    return powers


def _curved_columns(design: Design, alpha: float) -> list[str]:
    """Which numbers bend, clearest first, allowing for how many were tried.

    Each one found is added to the model before looking for the next. Otherwise a straight column
    that moves together with a bent one would look bent too. If none stands out, take the best.
    """
    chosen: list[str] = []
    while True:
        p_values = {name: p for name, (_, p) in _curve_tests(design).items() if name not in chosen}
        if not p_values:
            return chosen
        best = min(p_values, key=p_values.get)
        if p_values[best] * (len(p_values) + len(chosen)) >= alpha:
            return chosen or [best]
        chosen.append(best)
        values = _pulled_in(design)[best]
        curve = {f"{best} bent {power}": values**power for power in (2, 3)}
        design = design.extend(curve)
        if len(design.y) < ROWS_PER_COLUMN * (design.X.shape[1] + 3):
            return chosen


def _spline(design: Design, name: str) -> dict[str, np.ndarray]:
    values = design.X[name].to_numpy()
    knots = np.unique(np.quantile(values, [0.25, 0.5, 0.75]))
    return {
        f"{name} bend at {number + 1}": np.maximum(values - knot, 0) ** 2
        for number, knot in enumerate(knots)
        if (values > knot).sum() > RESAMPLES // 20
    }


def _strongest_product(design: Design) -> dict[str, np.ndarray]:
    """The pair of numbers whose product best explains what the straight line missed."""
    if not 2 <= len(design.numeric) <= 2 * MAX_NUMBERS_FOR_PRODUCTS:
        return {}
    results = {name: p for name, (_, p) in _product_tests(design).items() if p < 1}
    if not results:
        return {}
    best = min(results, key=results.get)
    first, second = next(
        pair for pair in combinations(design.numeric, 2) if " x ".join(pair) == best
    )
    return {best: (design.X[first] * design.X[second]).to_numpy()}


def _without(design: Design, marked: np.ndarray) -> Design:
    """Leave rows out, and any column that no longer says anything without them."""
    if not marked.any():
        return design
    rest = design.take(~marked)
    return rest.drop(redundant_columns(rest))


def _largest_shift(design: Design, marked: np.ndarray) -> float:
    """How far the coefficients move without these rows, in standard errors."""
    without = design.take(~marked)
    if redundant_columns(without):
        return float("inf")
    full, rest = design.fit(), without.fit()
    if rest.mse_resid < 1e-12 * full.mse_resid:
        return float("inf")  # the other rows lie exactly on a line
    return float(np.abs((full.params - rest.params)[1:] / rest.bse[1:]).max())


def _resampled_coefficients(design: Design) -> np.ndarray:
    """Refit on rows drawn at random with replacement, many times."""
    rng = np.random.default_rng(0)
    X = np.column_stack([np.ones(len(design.y)), design.X.to_numpy()])
    y = design.y
    if design.weights is not None:
        root = np.sqrt(design.weights)
        X, y = X * root[:, None], y * root
    draws = []
    for _ in range(RESAMPLES):
        rows = rng.integers(0, len(y), len(y))
        draws.append(np.linalg.lstsq(X[rows], y[rows], rcond=None)[0])
    return np.array(draws)
