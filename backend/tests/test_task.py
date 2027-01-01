import pandas as pd
import pytest

from autoinsight.engine.errors import DatasetError
from autoinsight.engine.task import suggest_task


@pytest.mark.parametrize(
    ("values", "column_type", "expected"),
    [
        ([f"{i}.5" for i in range(50)], "number", "regression"),
        ([str(i) for i in range(50)], "number", "regression"),
        (["1", "2", "3"] * 10, "number", "classification"),
        (["0.5", "1.5"] * 10, "number", "regression"),
        (["cat", "dog"] * 10, "category", "classification"),
        (["yes", "no"] * 10, "boolean", "classification"),
    ],
)
def test_suggestion(values, column_type, expected):
    column = pd.Series(values, name="target", dtype="str")
    assert suggest_task(column, column_type).task == expected


@pytest.mark.parametrize(
    ("values", "column_type", "code"),
    [
        (["a1", "a2"], "identifier", "unsuitable_target"),
        (["5", "5", None], "number", "constant_target"),
        (["inf", None], "number", "empty_target"),
    ],
)
def test_targets_that_cannot_work(values, column_type, code):
    with pytest.raises(DatasetError) as error:
        suggest_task(pd.Series(values, name="target", dtype="str"), column_type)
    assert error.value.code == code
