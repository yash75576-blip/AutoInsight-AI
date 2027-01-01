"""Suggest whether a target calls for regression or classification."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

from autoinsight.engine.errors import DatasetError
from autoinsight.engine.types import convert

MAX_NUMBER_CLASSES = 10  # whole numbers with this few different values may be class labels


@dataclass(frozen=True)
class TaskSuggestion:
    task: Literal["regression", "classification"]
    reason: str


def suggest_task(column: pd.Series, column_type: str) -> TaskSuggestion:
    """Raises DatasetError if the column cannot be predicted."""
    if column_type in ("identifier", "date", "text"):
        what = {"identifier": "an ID", "date": "a date", "text": "free text"}[column_type]
        raise DatasetError(
            "unsuitable_target",
            f"{column.name} looks like {what}, which cannot be predicted here. "
            "Choose another column, or change its type if that is wrong.",
        )

    values = convert(column, column_type).replace([np.inf, -np.inf], np.nan).dropna()
    unique = values.nunique()
    if unique == 0:
        raise DatasetError("empty_target", f"{column.name} has no values to learn from.")
    if unique == 1:
        raise DatasetError(
            "constant_target",
            f"{column.name} has the same value in every row, so there is nothing to predict.",
        )

    if column_type in ("category", "boolean"):
        return TaskSuggestion("classification", f"{column.name} has {unique} different groups")
    if unique <= MAX_NUMBER_CLASSES and (values % 1 == 0).all() and unique < len(values):
        return TaskSuggestion(
            "classification",
            f"{column.name} has only {unique} different whole numbers, so they may be labels. "
            "Choose regression if they are amounts",
        )
    return TaskSuggestion("regression", f"{column.name} is a number with {unique:,} values")
