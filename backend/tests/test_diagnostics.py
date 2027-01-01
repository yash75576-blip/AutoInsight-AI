"""Check the diagnostics against published values and simple planted problems.

These are the engine's own tests. The real error rates come from the separate simulated data
that Person B builds, so that the same person does not write both the detector and its exam.
"""

import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from hypothesis import given, settings
from hypothesis import strategies as st

from autoinsight.engine.diagnostics import (
    _alarm,
    diagnose,
    diagnose_design,
    influential_rows,
    normality_tests,
    shape_tests,
    spread_tests,
    time_tests,
    variance_inflation,
)
from autoinsight.engine.errors import DatasetError
from autoinsight.engine.linear import (
    added_column_tests,
    build_design,
    influence,
    redundant_columns,
    robust_covariance,
)
from autoinsight.engine.training import create_experiment
from autoinsight.engine.types import infer_types

# R's built-in `cars` data: speed, and distance needed to stop.
SPEED = [
    4, 4, 7, 7, 8, 9, 10, 10, 10, 11, 11, 12, 12, 12, 12, 13, 13, 13, 13, 14, 14, 14, 14, 15, 15,
    15, 16, 16, 17, 17, 17, 18, 18, 18, 18, 19, 19, 19, 20, 20, 20, 20, 20, 22, 23, 24, 24, 24, 24,
    25,
]  # fmt: skip
DISTANCE = [
    2, 10, 4, 22, 16, 10, 18, 26, 34, 17, 28, 14, 20, 24, 28, 26, 34, 34, 46, 26, 36, 60, 80, 20,
    26, 54, 32, 40, 32, 40, 50, 42, 56, 76, 84, 36, 46, 68, 32, 48, 52, 56, 64, 66, 54, 70, 92, 93,
    120, 85,
]  # fmt: skip


def design_of(y, **columns):
    features = pd.DataFrame(
        {
            name: pd.Series(values, dtype=object if isinstance(values[0], str) else "float64")
            for name, values in columns.items()
        }
    )
    return build_design(features, np.asarray(y, dtype=float))


def named(tests):
    return {test.name: test for test in tests}


def test_matches_r_on_the_cars_data():
    """lmtest::bptest, lmtest::dwtest and shapiro.test on lm(dist ~ speed, cars)."""
    design = design_of(DISTANCE, speed=SPEED)
    spread = named(spread_tests(design))["Breusch-Pagan"]
    assert spread.statistic == pytest.approx(3.2149, abs=1e-4)
    assert spread.p_value == pytest.approx(0.07297, abs=1e-5)
    assert named(time_tests(design))["Durbin-Watson"].statistic == pytest.approx(1.6762, abs=1e-4)
    normal = normality_tests(design)[0]
    assert normal.statistic == pytest.approx(0.94509, abs=1e-5)
    assert normal.p_value == pytest.approx(0.02152, abs=1e-5)


def test_vif_matches_r_on_the_longley_data():
    """car::vif(lm(Employed ~ ., longley))"""
    data = sm.datasets.longley.load_pandas()
    vifs = variance_inflation(
        design_of(data.endog, **{c: data.exog[c].tolist() for c in data.exog})
    )
    expected = {
        "GNPDEFL": 135.53, "GNP": 1788.51, "UNEMP": 33.62, "ARMED": 3.59, "POP": 399.15,
        "YEAR": 758.98,
    }  # fmt: skip
    for name, value in expected.items():
        assert vifs[name] == pytest.approx(value, rel=1e-3)


def test_cooks_distance_matches_r_on_the_stackloss_data():
    data = sm.datasets.stackloss.load_pandas()
    design = design_of(data.endog, **{c: data.exog[c].tolist() for c in data.exog})
    ours, theirs = influence(design.fit()), design.fit().get_influence()
    assert ours.cooks_distance[20] == pytest.approx(0.692, abs=1e-3)
    np.testing.assert_allclose(ours.leverage, theirs.hat_matrix_diag)
    np.testing.assert_allclose(ours.cooks_distance, theirs.cooks_distance[0])
    np.testing.assert_allclose(ours.outside_residual, theirs.resid_studentized_external)
    np.testing.assert_allclose(ours.dffits, theirs.dffits[0])


def test_robust_errors_match_statsmodels():
    fitted = problem("spread").fit()
    np.testing.assert_allclose(
        robust_covariance(fitted), fitted.get_robustcov_results("HC3").cov_params()
    )


def test_group_vif_does_not_depend_on_which_level_is_left_out():
    rng = np.random.default_rng(0)
    city = rng.choice(["a", "b", "c"], 300)
    x = rng.normal(size=300) + (city == "b")
    first = variance_inflation(design_of(x, x=x, city=city))
    swapped = np.where(city == "a", "z", city)
    second = variance_inflation(design_of(x, x=x, city=swapped))
    assert first["city"] == pytest.approx(second["city"])


def problem(kind, n=500, seed=0):
    """Simple planted problems, all strong enough to be easy."""
    rng = np.random.default_rng(seed)
    a, b = rng.normal(size=(2, n))
    noise = rng.normal(size=n)
    y = 5 + a - 0.5 * b + noise
    if kind == "curve":
        y = y + 0.7 * a**2
    elif kind == "log":
        y = np.exp(0.5 * a - 0.3 * b + 0.3 * noise)
    elif kind == "product":
        y = y + 0.7 * a * b
    elif kind == "spread":
        y = 5 + a - 0.5 * b + noise * np.exp(0.6 * a)
    elif kind == "both_ends":
        y = 5 + a - 0.5 * b + noise * np.exp(0.5 * np.abs(a))
    elif kind == "influence":
        a[100], y[100] = 8, -20
    elif kind == "time":
        for row in range(1, n):
            noise[row] += 0.6 * noise[row - 1]
        y = 5 + a - 0.5 * b + noise
    elif kind == "collinearity":
        b = a + 0.1 * rng.normal(size=n)
        y = 5 + a - 0.5 * b + noise
    return design_of(y, a=a, b=b)


@pytest.mark.parametrize(
    ("kind", "check", "remedy"),
    [
        ("curve", "shape", "squared_terms"),
        ("log", "shape", "log_target"),
        ("product", "shape", "interaction"),
        ("spread", "spread", "robust_standard_errors"),
        ("both_ends", "spread", "robust_standard_errors"),
        ("influence", "influence", "inspect_rows"),
        ("time", "time", "lagged_features"),
        ("collinearity", "collinearity", "drop_columns"),
    ],
)
def test_names_the_cause_and_the_first_remedy(kind, check, remedy):
    right = 0
    for seed in range(5):
        result = diagnose_design(problem(kind, seed=seed), ordered=True)
        cause = next((f for f in result.findings if f.check == result.root_cause), None)
        right += cause is not None and cause.check == check and cause.remedies[0].name == remedy
    assert right >= 4


def test_a_curve_is_not_reported_as_uneven_noise():
    """The example from the plan: the noise is even, but Breusch-Pagan or White fires anyway."""
    design = problem("curve", n=1000, seed=1)
    assert _alarm(spread_tests(design))
    result = diagnose_design(design)
    assert [finding.check for finding in result.findings] == ["shape"]
    assert result.findings[0].remedies[0].solved
    assert ("spread", "shape") in {(s["check"], s["caused_by"]) for s in result.symptoms}


def test_mild_uneven_noise_in_many_rows_is_low_severity():
    """A tiny p-value must not turn into a big warning."""
    rng = np.random.default_rng(0)
    x = rng.normal(size=20_000)
    result = diagnose_design(design_of(x + rng.normal(size=20_000) * np.exp(0.05 * x), x=x))
    finding = result.findings[0]
    assert finding.check == "spread"
    assert min(test.p_value for test in finding.tests) < 1e-6
    assert finding.severity == "low"


def test_influential_row_is_named_and_never_deleted():
    design = problem("influence")
    rows = np.arange(1000, 1500)
    result = diagnose_design(design, rows)
    finding = next(finding for finding in result.findings if finding.check == "influence")
    assert finding.rows == [1100]
    assert result.rows == 500


def test_false_alarms_on_clean_data_are_near_five_percent():
    """A quick guard. With 300 runs, chance allows roughly 2% to 8.5%."""
    alarms = np.zeros(4)
    for seed in range(300):
        rng = np.random.default_rng(seed)
        x = rng.normal(size=(300, 3))
        y = x @ [1, 0.5, 0] + rng.normal(size=300)
        design = design_of(y, a=x[:, 0], b=x[:, 1], c=x[:, 2])
        tests = (shape_tests, spread_tests, time_tests, normality_tests)
        alarms += [_alarm(run(design)) for run in tests]
        assert not influential_rows(design).any()
    assert ((alarms / 300 > 0.015) & (alarms / 300 < 0.09)).all(), alarms / 300


def test_a_lower_alpha_gives_fewer_false_alarms():
    """Needed to compare methods at the same overall false-alarm rate."""
    usual = strict = 0
    for seed in range(150):
        design = problem("clean", n=300, seed=seed)
        usual += diagnose_design(design, ordered=True).root_cause is not None
        strict += diagnose_design(design, ordered=True, alpha=0.01).root_cause is not None
    assert 0.08 < usual / 150 < 0.32
    assert strict / 150 < 0.10
    assert diagnose_design(problem("curve"), alpha=0.001).root_cause == "shape"


@pytest.mark.parametrize("rows", [200, 1000])
def test_finds_an_s_shape_and_suggests_a_spline(rows):
    rng = np.random.default_rng(1)
    a, b = rng.normal(size=(2, rows))
    y = a + b + 4 * (np.tanh(2 * a) - 0.8 * a) + rng.normal(size=rows)
    result = diagnose_design(design_of(y, a=a, b=b))
    assert result.root_cause == "shape"
    assert result.findings[0].columns == ["a"]
    assert result.findings[0].remedies[0].name == "spline"


def test_a_straight_column_related_to_a_bent_one_is_not_blamed():
    blamed = []
    for seed in range(40):
        rng = np.random.default_rng(seed)
        a, noise, error = rng.normal(size=(3, 1000))
        b = 0.7 * a + 0.7 * noise
        finding = diagnose_design(design_of(a + b + a**2 + error, a=a, b=b), alpha=0.01).findings[0]
        blamed.append(finding.columns)
    assert all(columns[0] == "a" for columns in blamed)
    assert sum(columns == ["a"] for columns in blamed) >= 38


def test_finds_a_product_in_a_small_table():
    rng = np.random.default_rng(2)
    columns = dict(zip("abcd", rng.normal(size=(4, 200)), strict=True))
    y = columns["a"] + 0.6 * columns["c"] * columns["d"] + rng.normal(size=200)
    finding = diagnose_design(design_of(y, **columns)).findings[0]
    assert finding.check == "shape"
    assert finding.remedies[0].name == "interaction"
    assert "c x d" in finding.remedies[0].description


def test_lopsided_columns_do_not_look_curved():
    alarms = 0
    for seed in range(300):
        rng = np.random.default_rng(seed)
        a, b = rng.lognormal(size=(2, 200))
        tests = shape_tests(design_of(a + b + rng.normal(size=200), a=a, b=b))
        alarms += min(test.p_value for test in tests) * len(tests) < 0.05
    assert alarms / 300 < 0.10


@pytest.mark.parametrize("weighted", [False, True])
def test_added_columns_match_a_full_refit(weighted):
    rng = np.random.default_rng(3)
    a, b = rng.normal(size=(2, 120))
    design = design_of(a**2 + rng.normal(size=120) * (1 + abs(a)), a=a, b=b)
    weights = rng.uniform(0.2, 3, 120) if weighted else np.ones(120)
    design = replace(design, weights=weights if weighted else None)
    extra = np.column_stack([design.X["a"] ** 2, design.X["a"] ** 3])
    root = np.sqrt(weights)
    exog = np.column_stack([np.ones(120), design.X, extra]) * root[:, None]
    full = sm.OLS(design.y * root, exog).fit(cov_type="HC3", use_t=True)
    expected = full.f_test(np.eye(5)[-2:])
    statistic, p_value = added_column_tests(design, [extra])[0]
    assert statistic == pytest.approx(float(expected.fvalue))
    assert p_value == pytest.approx(float(expected.pvalue))


def test_exact_copies_are_dropped_and_named():
    rng = np.random.default_rng(0)
    a, b = rng.normal(size=(2, 200))
    design = design_of(a + b + rng.normal(size=200), a=a, b=b, total=a + b, twice=2 * a + 3)
    assert redundant_columns(design) == ["total", "twice"]
    result = diagnose_design(design)
    assert result.root_cause == "redundant_columns"
    assert result.findings[0].remedies[0].solved


def experiment(n=300, **options):
    rng = np.random.default_rng(0)
    table = pd.DataFrame(
        {
            "area": rng.normal(1000, 200, n).round(1),
            "city": rng.choice(["Pune", "Delhi", "Mysuru"], n),
            "garage": rng.choice(["yes", "no"], n),
            "day": pd.date_range("2024-01-01", periods=n).strftime("%Y-%m-%d"),
        }
    )
    table["price"] = table["area"] * 3 + 200 * (table["city"] == "Delhi") + rng.normal(0, 100, n)
    table.loc[:20, "area"] = None
    table = table.astype("str").mask(table.isna())
    return create_experiment(table, infer_types(table), "price", "regression", **options)


def test_runs_on_an_experiment_and_saves_as_json():
    trial = experiment()
    result = diagnose(trial)
    assert result.rows == len(trial.split.development)
    json.dumps(result.to_dict(), allow_nan=False)
    assert next(c for c in result.checks if c["check"] == "time")["skipped"]


def test_the_test_set_stays_locked():
    trial, spoiled = experiment(), experiment()
    spoiled.target = spoiled.target.copy()
    spoiled.target[spoiled.split.test] = 1e9
    spoiled.features.loc[spoiled.split.test, "area"] = -1e9
    assert diagnose(trial) == diagnose(spoiled)


def test_time_check_runs_only_with_a_declared_order():
    checks = {c["check"]: c for c in diagnose(experiment(time_column="day")).checks}
    assert checks["time"]["skipped"] is None
    assert len(checks["time"]["tests"]) == 2


def test_clear_errors():
    with pytest.raises(DatasetError) as error:
        x = np.random.default_rng(0).normal(size=50)
        diagnose_design(design_of(2 * x + 1, x=x))
    assert error.value.code == "perfect_fit"
    with pytest.raises(DatasetError) as error:
        rng = np.random.default_rng(0)
        x = rng.normal(size=(20, 10))
        diagnose_design(design_of(x[:, 0], **{f"x{i}": x[:, i] for i in range(10)}))
    assert error.value.code == "too_few_rows_for_checks"


def odd_column(kind, rng, n):
    return {
        "plain": lambda: rng.normal(size=n),
        "three values": lambda: rng.integers(0, 3, n).astype(float),
        "one spike": lambda: np.r_[1e6, np.zeros(n - 1)],
        "huge range": lambda: rng.lognormal(0, 3, n),
        "half missing": lambda: np.where(rng.random(n) < 0.5, np.nan, rng.normal(size=n)),
        "constant": lambda: np.ones(n),
        "category": lambda: rng.choice(["a", "b", "rare"], n, p=[0.6, 0.39, 0.01]).tolist(),
    }[kind]()


@pytest.mark.filterwarnings("error")
@given(st.integers(0, 10_000), st.data())
@settings(max_examples=100, deadline=None)
def test_odd_tables_give_a_diagnosis_or_a_clear_error(seed, data):
    rng = np.random.default_rng(seed)
    n = data.draw(st.integers(20, 150))
    kinds = ["plain", "three values", "one spike", "huge range", "half missing", "constant"]
    chosen = data.draw(st.lists(st.sampled_from([*kinds, "category"]), min_size=1, max_size=5))
    target = odd_column(data.draw(st.sampled_from(kinds[:4])), rng, n)
    columns = {f"x{number}": odd_column(kind, rng, n) for number, kind in enumerate(chosen)}
    if data.draw(st.booleans()):
        columns["copy"] = columns["x0"]
    try:
        result = diagnose_design(design_of(target, **columns), ordered=data.draw(st.booleans()))
    except DatasetError:
        return
    json.dumps(result.to_dict(), allow_nan=False)
