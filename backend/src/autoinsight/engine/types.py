"""Guess what each column holds, and say why.

The guess is only a suggestion. The user can change it, and `convert` then reads the same
text again as the type they chose.
"""

import re
from dataclasses import dataclass
from typing import Literal, get_args

import numpy as np
import pandas as pd

ColumnType = Literal["number", "category", "boolean", "date", "text", "identifier"]
COLUMN_TYPES: tuple[str, ...] = get_args(ColumnType)

MOSTLY = 0.95  # share of values that must fit before we call a column a number or a date
MIN_ROWS_FOR_ID = 20  # in a tiny table, all values can differ by chance
MAX_CATEGORIES = 20  # up to this many different values is always a category...
MAX_CATEGORY_SHARE = 0.5  # ...and above it, values must repeat this much
LONG_TEXT = 50  # average number of characters

YES_NO = ({"yes", "no"}, {"true", "false"}, {"y", "n"}, {"t", "f"}, {"0", "1"})
ID_WORDS = {"id", "uuid", "guid"}

# Day first comes before month first, so an ambiguous date such as 03/04/2025 is read as 3 April.
DATE_FORMATS = {
    "ISO8601": "year-month-day",
    "%d/%m/%Y": "day/month/year",
    "%m/%d/%Y": "month/day/year",
    "%d-%m-%Y": "day-month-year",
    "%m-%d-%Y": "month-day-year",
    "%d.%m.%Y": "day.month.year",
    "%Y/%m/%d": "year/month/day",
    "%d/%m/%y": "day/month/short year",
    "%m/%d/%y": "month/day/short year",
    "%d %b %Y": "day month-name year",
    "%d-%b-%Y": "day-month-name-year",
    "%d %B %Y": "day month-name year",
    "%b %d, %Y": "month-name day, year",
    "%B %d, %Y": "month-name day, year",
    "%b %d %Y": "month-name day year",
    "%B %d %Y": "month-name day year",
    "%d/%m/%Y %H:%M": "day/month/year and time",
    "%m/%d/%Y %H:%M": "month/day/year and time",
    "%d/%m/%Y %H:%M:%S": "day/month/year and time",
    "%m/%d/%Y %H:%M:%S": "month/day/year and time",
}


@dataclass(frozen=True)
class TypeGuess:
    type: ColumnType
    reason: str


def infer_types(table: pd.DataFrame) -> dict[str, TypeGuess]:
    return {name: infer_type(table[name]) for name in table.columns}


def infer_type(column: pd.Series) -> TypeGuess:
    """The order of these checks matters: the most specific types are tried first."""
    values = column.dropna()
    if values.empty:
        return TypeGuess("category", "Every value is missing, so the type is unknown")

    unique = values.nunique()
    lowered = set(values.unique()) if unique > 2 else {value.lower() for value in values.unique()}
    for pair in YES_NO:
        if lowered == pair:
            first, second = sorted(pair, reverse=pair != {"0", "1"})
            return TypeGuess("boolean", f"Only {first} and {second} values")

    if _has_id_name(str(column.name)) and not values.str.contains(r"[\s.]", regex=True).any():
        return TypeGuess("identifier", "The column name says it is an ID")

    if values.str.fullmatch(r"0\d+").any() and values.str.fullmatch(r"\d+").all():
        if unique == len(values) >= MIN_ROWS_FOR_ID:
            return TypeGuess("identifier", "Every value is a different code")
        return TypeGuess("category", "Codes with leading zeros, not amounts")

    numbers = to_numbers(values)
    readable = int(numbers.notna().sum())
    if readable >= MOSTLY * len(values):
        if readable == len(values) and _counts_up(numbers):
            return TypeGuess("identifier", "The values count up by 1, like row numbers")
        return TypeGuess("number", _how_many(readable, len(values), "numbers"))

    dates, date_format = to_dates(values)
    readable = int(dates.notna().sum())
    if readable >= MOSTLY * len(values):
        reason = _how_many(readable, len(values), "dates")
        reason += f", read as {DATE_FORMATS[date_format]}"
        swapped = date_format.replace("%d/%m", "%m/%d").replace("%d-%m", "%m-%d")
        if swapped != date_format and _parse_dates(values, swapped).notna().sum() == readable:
            reason += f". They also fit {DATE_FORMATS[swapped]}, so please check"
        return TypeGuess("date", reason)

    length = values.str.len().mean()
    if length > LONG_TEXT:
        return TypeGuess("text", f"Long text, about {length:.0f} characters on average")
    if unique == len(values) >= MIN_ROWS_FOR_ID and not values.str.contains(r"\s").any():
        return TypeGuess("identifier", "Every value is a different code")
    if unique <= MAX_CATEGORIES:
        plural = "value" if unique == 1 else "values"
        return TypeGuess("category", f"Only {unique} different text {plural}")
    if unique <= MAX_CATEGORY_SHARE * len(values):
        return TypeGuess("category", f"{unique} different text values that repeat")
    return TypeGuess("text", "Text that is mostly different in each row")


def convert(column: pd.Series, column_type: str) -> pd.Series:
    """Read a text column as the given type. Values that do not fit become missing."""
    if column_type not in COLUMN_TYPES:
        raise ValueError(f"Unknown column type: {column_type}")
    if column_type == "number":
        return to_numbers(column)
    if column_type == "date":
        return to_dates(column)[0]
    return column


def to_numbers(column: pd.Series) -> pd.Series:
    """Read text as numbers, trying the three common ways of writing them.

    The readings are 1234.5, then 1,234.5, then 1234,5. The one that fits the most values
    wins, and the earlier one wins a tie. Infinity stays infinite, so the profile can report it.
    """
    readings = [_plain_numbers(column)]
    if readings[0].notna().sum() == column.notna().sum():
        return readings[0]
    thousands = column.where(column.str.fullmatch(r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?", na=False))
    decimal = column.where(column.str.fullmatch(r"[+-]?\d+,\d+", na=False))
    for reading in (thousands.str.replace(",", ""), decimal.str.replace(",", ".")):
        readings.append(readings[0].fillna(_plain_numbers(reading)))
    return max(readings, key=lambda numbers: numbers.notna().sum())


def _plain_numbers(column: pd.Series) -> pd.Series:
    return pd.to_numeric(column, errors="coerce").astype("float64")


def to_dates(column: pd.Series) -> tuple[pd.Series, str]:
    """Try each known format on the whole column and keep the one that fits the most values."""
    present = column.dropna()
    sample = present.head(1000)
    best = pd.Series(pd.NaT, index=column.index, dtype="datetime64[us]")
    best_format, best_count = "ISO8601", 0
    for date_format in DATE_FORMATS:
        if _parse_dates(sample, date_format).notna().mean() < 0.5:
            continue
        parsed = _parse_dates(column, date_format)
        count = int(parsed.notna().sum())
        if count > best_count:
            best, best_format, best_count = parsed, date_format, count
        if count == len(present):
            break
    return best, best_format


def _parse_dates(column: pd.Series, date_format: str) -> pd.Series:
    if date_format == "ISO8601":
        # pandas also accepts scraps such as "/1" here, and reads them as the year 0.
        column = column.where(column.str.match(r"\d{4}", na=False))
    parsed = pd.to_datetime(column, format=date_format, errors="coerce", utc=True)
    parsed = parsed.dt.tz_localize(None).astype("datetime64[us]")
    return parsed.where(parsed.dt.year.between(1000, 9999))


def _has_id_name(name: str) -> bool:
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)  # customerId -> customer Id
    return not ID_WORDS.isdisjoint(re.split(r"[^a-z0-9]+", words.lower()))


def _counts_up(numbers: pd.Series) -> bool:
    if len(numbers) < MIN_ROWS_FOR_ID or not (np.diff(numbers.to_numpy()) == 1).all():
        return False
    return not numbers.between(1800, 2100).all()  # a run of years is not a row number


def _how_many(readable: int, total: int, what: str) -> str:
    if readable == total:
        return f"All values are {what}"
    return f"{readable:,} of {total:,} values are {what}"
