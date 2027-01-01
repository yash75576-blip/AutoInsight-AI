import json
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from autoinsight.engine.errors import DatasetError
from autoinsight.engine.loading import load_csv
from autoinsight.engine.profiling import profile
from autoinsight.engine.task import suggest_task
from autoinsight.engine.types import COLUMN_TYPES, TypeGuess

COLUMN_KEYS = {
    "name", "type", "reason", "missing", "missing_percent", "unique", "stats", "date_range",
    "top_values",
}  # fmt: skip


def check_rules(result):
    """The promises in docs/profile-format.md."""
    json.dumps(result, allow_nan=False)
    assert len(result["columns"]) == result["n_columns"]
    names = [column["name"] for column in result["columns"]]
    assert len(set(names)) == len(names)
    for column in result["columns"]:
        assert set(column) == COLUMN_KEYS
        assert column["type"] in COLUMN_TYPES
        present = result["n_rows"] - column["missing"]
        assert 0 <= column["unique"] <= present <= result["n_rows"]
        assert (column["stats"] is not None) == (column["type"] == "number")
        assert (column["top_values"] is not None) == (column["type"] in ("category", "boolean"))
        if column["top_values"] is not None:
            counts = [item["count"] for item in column["top_values"]]
            assert counts == sorted(counts, reverse=True)
            assert sum(counts) <= present
            if column["unique"] <= 10:
                assert sum(counts) == present
    for warning in result["warnings"]:
        assert warning["column"] is None or warning["column"] in names


def test_statistics_match_numpy(load):
    values = np.random.default_rng(0).gamma(2, 3, size=500)
    text = "x\n" + "\n".join(repr(float(value)) for value in values)
    stats = profile(load(text), 1)["columns"][0]["stats"]
    assert stats["mean"] == pytest.approx(values.mean())
    assert stats["median"] == pytest.approx(np.median(values))
    assert stats["std"] == pytest.approx(values.std(ddof=1))
    centred = values - values.mean()
    biased = (centred**3).mean() / (centred**2).mean() ** 1.5
    n = len(values)
    assert stats["skew"] == pytest.approx(biased * (n * (n - 1)) ** 0.5 / (n - 2))


def test_duplicates_count_extra_copies_only(load):
    assert profile(load("a,b\n1,x\n1,x\n1,x\n2,y\n"), 1)["duplicate_rows"] == 2


def test_user_types_replace_the_guesses(load):
    dataset = load("rating\n1\n2\n2\n")
    column = profile(dataset, 1, {"rating": TypeGuess("category", "Chosen by you")})["columns"][0]
    assert column["top_values"][0] == {"value": "2", "count": 2}


cell = st.one_of(
    st.none(),
    st.text(st.characters(exclude_categories=["Cs", "Cc"]), max_size=12),
    st.integers().map(str),
    st.floats().map(str),
    st.dates().map(str),
    st.sampled_from(["yes", "no", "0", "1", "NA", " ", "inf", "1,5", "1,234", "03/04/2025"]),
)


@st.composite
def tables(draw):
    width = draw(st.integers(1, 5))
    header = draw(
        st.lists(st.sampled_from(["a", "b", "id", "", " a "]), min_size=width, max_size=width)
    )
    rows = draw(st.lists(st.lists(cell, min_size=width, max_size=width), min_size=1, max_size=30))
    return pd.DataFrame(rows, columns=header)


@given(tables())
@settings(max_examples=300, deadline=None)
def test_profiling_never_crashes_and_counts_add_up(table):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "random.csv"
        table.to_csv(path, index=False, quoting=1)  # quote every cell
        dataset = load_csv(path, folder)
        result = profile(dataset, 1)
        assert result["n_rows"] == len(table)
        assert result["n_columns"] == len(table.columns)
        check_rules(result)
        for column in result["columns"]:
            try:
                suggest_task(dataset.table[column["name"]], column["type"])
            except DatasetError:
                pass


@given(st.binary(max_size=300))
@settings(max_examples=300, deadline=None)
def test_any_bytes_give_a_profile_or_a_clear_error(content):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "random.csv"
        path.write_bytes(content)
        try:
            dataset = load_csv(path, folder)
        except DatasetError as error:
            assert error.message
        else:
            check_rules(profile(dataset, 1))


@pytest.mark.parametrize(
    ("values", "asks"),
    [
        ([1, 2, 3] * 10, "category"),  # groups
        ([2, 1] * 15, "category"),
        ([0, 1, 2] * 10, None),  # a count usually starts at 0
        ([1, 3, 4] * 10, None),
        ([row // 2 + 500 for row in range(30)], "identifier"),  # two rows for each person
        ([row % 15 + 500 for row in range(30)], None),
        ([row // 2 + 1990 for row in range(30)], None),  # years
        ([row // 2 + 0.5 for row in range(30)], None),
    ],
)
def test_asks_about_numbers_that_may_be_labels(load, values, asks):
    dataset = load(
        "size,x\n" + "".join(f"{value},{i * 7 % 30}.5\n" for i, value in enumerate(values))
    )
    result = profile(dataset, 1)
    assert result["columns"][0]["type"] == "number"  # the guess never changes
    questions = [w["message"] for w in result["warnings"] if w["code"] == "possible_code"]
    assert len(questions) == (asks is not None)
    assert all(f"type to {asks}" in question for question in questions)
