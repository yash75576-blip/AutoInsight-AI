import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from autoinsight.engine.errors import DatasetError
from autoinsight.engine.splits import split_rows


def make(n=200, classification=True, split_seed=0, **options):
    rng = np.random.default_rng(0)
    labels = pd.Series(rng.integers(0, 2, n) if classification else rng.normal(size=n))
    options.setdefault("duplicates", np.arange(n))
    return labels, split_rows(
        np.arange(n), labels, classification=classification, seed=split_seed, **options
    )


def check_partition(split, n):
    """Every row is used, and no row is both trained on and scored."""
    assert not set(split.test) & set(split.development)
    assert len(split.test) + len(split.development) == n
    for train, score in split.folds:
        assert len(train) and len(score)
        assert not set(train) & set(score)


@pytest.mark.parametrize("classification", [True, False])
def test_random_split(classification):
    labels, split = make(classification=classification)
    check_partition(split, 200)
    assert len(split.test) == pytest.approx(40, abs=1)
    scored = np.concatenate([score for _, score in split.folds])
    assert sorted(scored) == sorted(split.development)
    if classification:
        for _, score in split.folds:
            assert labels[score].mean() == pytest.approx(labels.mean(), abs=0.05)


def test_the_seed_decides_the_split():
    one, same, other = (make(n=200, split_seed=s) for s in (1, 1, 2))
    np.testing.assert_array_equal(one[1].test, same[1].test)
    assert set(one[1].test) != set(other[1].test)


@given(st.integers(0, 10_000), st.booleans(), st.booleans())
@settings(max_examples=150, deadline=None)
def test_duplicates_and_groups_stay_together(seed, classification, use_groups):
    rng = np.random.default_rng(seed)
    n = 240
    duplicates = rng.integers(0, 150, n)
    values = rng.integers(0, 2, 150) if classification else rng.normal(size=150)
    groups = rng.integers(0, 60, n) if use_groups else None
    if use_groups:
        duplicates = np.where(rng.random(n) < 0.95, np.arange(n) + 150, duplicates)
        values = np.concatenate([values, rng.integers(0, 2, n)])
    labels = pd.Series(values[duplicates])
    try:
        split = split_rows(
            np.arange(n), labels, classification=classification, duplicates=duplicates,
            groups=groups, seed=seed,
        )  # fmt: skip
    except DatasetError as error:
        assert error.code in {"too_few_rows", "class_missing_from_training"}
        return
    check_partition(split, n)
    pairs = [(split.development, split.test), *split.folds]
    for train, score in pairs:
        assert not set(duplicates[train]) & set(duplicates[score])
        if use_groups:
            assert not set(groups[train]) & set(groups[score])


def test_time_split_trains_on_the_past_only():
    rng = np.random.default_rng(1)
    times = pd.Series(pd.Timestamp("2025-01-01") + pd.to_timedelta(rng.integers(0, 60, 300), "D"))
    _, split = make(300, times=times)
    check_partition(split, 300)
    for train, score in [(split.development, split.test), *split.folds]:
        assert times[train].max() < times[score].min()


def test_row_numbers_are_kept():
    rows = np.arange(1000, 1100)
    split = split_rows(
        rows, pd.Series(np.arange(100.0)), classification=False, duplicates=np.arange(100)
    )
    assert set(split.test) | set(split.development) == set(rows)


@pytest.mark.parametrize(
    ("labels", "options", "code"),
    [
        ([0, 1] * 3, {}, "too_few_rows"),
        ([0] * 97 + [1] * 3, {}, "rare_class"),
        ([0, 1] * 50, {"groups": np.repeat(["a", "b"], 50)}, "too_few_rows"),
        ([0, 1] * 50, {"times": pd.Series([pd.Timestamp("2025-01-01")] * 100)}, "too_few_times"),
        (
            [0] * 90 + [1] * 10,
            {"times": pd.Series(pd.date_range("2025-01-01", periods=100))},
            "class_missing_from_training",
        ),
    ],
)
def test_impossible_splits_give_a_clear_error(labels, options, code):
    rows = np.arange(len(labels))
    with pytest.raises(DatasetError) as error:
        split_rows(rows, pd.Series(labels), classification=True, duplicates=rows, **options)
    assert error.value.code == code
