"""Turn columns into numbers a model can use.

Everything that learns from data, such as a median or a list of cities, lives inside one
scikit-learn Pipeline. Scikit-learn then relearns it from the training rows of every fold, and
the rows being scored cannot influence it.
"""

from collections.abc import Mapping

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from autoinsight.engine.types import TypeGuess, convert

MAX_CATEGORIES = 30  # per column; rarer values share one "other" column
USABLE_TYPES = ("number", "category", "boolean", "date")


def prepare_features(
    table: pd.DataFrame, types: Mapping[str, TypeGuess], leave_out: set[str]
) -> pd.DataFrame:
    """Read each column as its type. IDs and free text are left out.

    This learns nothing from the target, so it is safe to run before the split.
    """
    features = {}
    for name in table.columns:
        column_type = types[name].type
        if name in leave_out or column_type not in USABLE_TYPES:
            continue
        values = convert(table[name], column_type)
        if column_type == "number":
            features[name] = values.replace([np.inf, -np.inf], np.nan)
        elif column_type == "date":
            # Models need numbers, so a date becomes its position, month and day of the week.
            days = (values - pd.Timestamp("1970-01-01")) / pd.Timedelta(days=1)
            features[f"{name} (days)"] = days
            features[f"{name} (month)"] = values.dt.month.astype("float64")
            features[f"{name} (weekday)"] = values.dt.day_of_week.astype("float64")
        else:
            features[name] = values.astype(object).where(values.notna(), np.nan)
    return pd.DataFrame(features, index=table.index)


def build_pipeline(features: pd.DataFrame, model) -> Pipeline:
    numbers = [name for name in features if features[name].dtype == "float64"]
    categories = [name for name in features if name not in numbers]
    steps = ColumnTransformer(
        [
            (
                "numbers",
                make_pipeline(
                    SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                    StandardScaler(),
                ),
                numbers,
            ),
            (
                "categories",
                make_pipeline(
                    SimpleImputer(
                        strategy="constant", fill_value="(missing)", keep_empty_features=True
                    ),
                    OneHotEncoder(
                        handle_unknown="infrequent_if_exist", max_categories=MAX_CATEGORIES
                    ),
                ),
                categories,
            ),
        ]
    )
    return Pipeline([("prepare", steps), ("model", model)])
