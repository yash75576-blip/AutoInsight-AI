"""Describe a table: what is in each column, and what looks wrong.

The output follows docs/profile-format.md. Nothing here uses the target, so it is safe to run
on all rows before the data is split.
"""

import math
from collections.abc import Mapping

import numpy as np
import pandas as pd

from autoinsight.engine.loading import Dataset
from autoinsight.engine.types import TypeGuess, convert, infer_types

HIGH_MISSING_PERCENT = 20
TOP_VALUES = 10
MAX_CODES = 10  # whole numbers 1, 2, 3... up to this many may stand for groups


def profile(
    dataset: Dataset, dataset_id: int, types: Mapping[str, TypeGuess] | None = None
) -> dict:
    """Pass `types` to use the user's corrections instead of our guesses."""
    table = dataset.table
    types = types or infer_types(table)
    columns: list[dict] = []
    warnings: list[dict] = []

    duplicates = int(table.duplicated().sum())
    if duplicates:
        rows = "1 row is an exact copy" if duplicates == 1 else f"{duplicates:,} rows are copies"
        warnings.append(_warning("duplicate_rows", None, f"{rows} of an earlier row."))
    for new_name, original in dataset.renamed_columns.items():
        why = f"Another column is also called {original!r}" if original else "This had no name"
        warnings.append(_warning("renamed_column", new_name, f"{why}, so we named it {new_name}."))

    for name in table.columns:
        column, column_warnings = _profile_column(table[name], types[name])
        columns.append(column)
        warnings.extend(column_warnings)

    return {
        "dataset_id": dataset_id,
        "filename": dataset.filename,
        "n_rows": len(table),
        "n_columns": len(table.columns),
        "duplicate_rows": duplicates,
        "columns": columns,
        "warnings": warnings,
    }


def _profile_column(text: pd.Series, guess: TypeGuess) -> tuple[dict, list[dict]]:
    name = str(text.name)
    values = convert(text, guess.type)
    warnings = []

    unreadable = int((text.notna() & values.isna()).sum())
    if unreadable:
        warnings.append(
            _warning(
                "unreadable_values",
                name,
                f"Values that are not a {guess.type} count as missing: {unreadable:,}.",
            )
        )
    if guess.type == "number":
        infinite = np.isinf(values)
        if infinite.any():
            warnings.append(
                _warning(
                    "infinite_values",
                    name,
                    f"Infinite values count as missing: {int(infinite.sum()):,}.",
                )
            )
            values = values.mask(infinite)

    present = values.dropna()
    missing = len(values) - len(present)
    missing_percent = 100 * missing / len(values)
    unique = int(present.nunique())

    if missing_percent > HIGH_MISSING_PERCENT:
        warnings.append(
            _warning("high_missing", name, f"{missing_percent:.1f}% of the values are missing.")
        )
    if guess.type == "identifier":
        warnings.append(
            _warning("likely_identifier", name, "This looks like an ID. Leave it out of training.")
        )
    if unique == 1:
        warnings.append(
            _warning(
                "constant_column",
                name,
                "Every row has the same value, so this column cannot help a model."
                if missing == 0
                else "Every value that is present is the same.",
            )
        )

    if guess.type == "number" and (question := _maybe_labels(name, present)):
        warnings.append(_warning("possible_code", name, question))

    column = {
        "name": name,
        "type": guess.type,
        "reason": guess.reason,
        "missing": missing,
        "missing_percent": missing_percent,
        "unique": unique,
        "stats": _number_stats(present) if guess.type == "number" else None,
        "date_range": _date_range(present) if guess.type == "date" else None,
        "top_values": _top_values(present) if guess.type in ("category", "boolean") else None,
    }
    return column, warnings


def _maybe_labels(name: str, numbers: pd.Series) -> str | None:
    """Ask about whole numbers that may be names for groups or people, such as race 1, 2 or 3.

    Only the user knows what a number means, so this never changes the type.
    """
    if not (numbers % 1 == 0).all():
        return None
    unique = numbers.nunique()
    if 2 <= unique <= MAX_CODES and numbers.min() == 1 and numbers.max() == unique:
        return (
            f"{name} only holds the whole numbers 1 to {unique}. If they stand for groups, "
            "change the type to category. If they are amounts, keep it."
        )
    # An ID that covers several rows usually keeps those rows together. Years do too.
    blocks = int((numbers.diff() != 0).sum())
    several_rows = len(numbers) >= 1.5 * unique
    if unique > MAX_CODES and blocks == unique and several_rows:
        if not numbers.between(1800, 2100).all():
            return (
                f"Rows with the same {name} sit together, as they do for an ID. If it names a "
                "person or thing, change the type to identifier. If it is an amount, keep it."
            )
    return None


def _number_stats(numbers: pd.Series) -> dict:
    # Very large values can overflow while being squared. _finite turns the result into None.
    with np.errstate(all="ignore"):
        return {
            "mean": _finite(numbers.mean()),
            "median": _finite(numbers.median()),
            "std": _finite(numbers.std()),
            "min": _finite(numbers.min()),
            "max": _finite(numbers.max()),
            "skew": _finite(numbers.skew()) if numbers.nunique() > 1 else None,
        }


def _finite(value: float) -> float | None:
    """JSON has no NaN or infinity, so a number we cannot calculate becomes null."""
    return float(value) if math.isfinite(value) else None


def _date_range(dates: pd.Series) -> dict | None:
    if dates.empty:
        return None
    return {"min": dates.min().date().isoformat(), "max": dates.max().date().isoformat()}


def _top_values(values: pd.Series) -> list[dict]:
    # Equal counts are sorted by value, so the same file always gives the same list.
    counts = values.value_counts().rename_axis("value").reset_index(name="count")
    counts = counts.sort_values(["count", "value"], ascending=[False, True]).head(TOP_VALUES)
    return [
        {"value": str(value), "count": int(count)}
        for value, count in zip(counts["value"], counts["count"], strict=True)
    ]


def _warning(code: str, column: str | None, message: str) -> dict:
    return {"code": code, "column": column, "message": message}
