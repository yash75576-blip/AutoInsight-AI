"""Train models on the same folds, compare them fairly, and keep the test set locked."""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from sklearn.base import clone
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    log_loss,
    mean_absolute_error,
    r2_score,
    roc_auc_score,
    root_mean_squared_error,
)
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

from autoinsight.engine.errors import DatasetError
from autoinsight.engine.preprocessing import build_pipeline, prepare_features
from autoinsight.engine.splits import Split, find_duplicates, split_rows
from autoinsight.engine.types import TypeGuess, convert

Task = Literal["regression", "classification"]
SUSPECT_SCORE = 0.95  # one column alone scoring this high deserves a question
FOREST_WORK = 4_000_000  # trees times training rows; bigger tables get fewer trees, to save time
LOWER_IS_BETTER = {"rmse", "mae", "log_loss"}


class Cancelled(Exception):
    """The user stopped the training."""


@dataclass
class ModelResult:
    name: str
    fold_scores: list[dict[str, float | None]]
    train_scores: list[dict[str, float | None]]  # a large gap to fold_scores means overfitting

    def average(self, metric: str) -> float | None:
        return _summary(self.fold_scores, metric, np.mean)

    def spread(self, metric: str) -> float | None:
        return _summary(self.fold_scores, metric, lambda values: np.std(values, ddof=1))


@dataclass
class Experiment:
    """One question about one table: this target, with these rows locked away."""

    task: Task
    target_name: str
    features: pd.DataFrame
    target: np.ndarray  # numbers, or class numbers that point into `classes`
    classes: list[str]  # empty for regression
    split: Split
    rows_without_target: int
    rows_without_time: int
    times: pd.Series | None = None  # when each row happened, if the user declared an order
    test_openings: list[str] = field(default_factory=list)  # model names, in order

    @property
    def main_metric(self) -> str:
        if self.task == "regression":
            return "rmse"
        return "roc_auc" if len(self.classes) == 2 else "log_loss"


def create_experiment(
    table: pd.DataFrame,
    types: Mapping[str, TypeGuess],
    target: str,
    task: Task,
    *,
    group_column: str | None = None,
    time_column: str | None = None,
    leave_out: set[str] = frozenset(),
    n_folds: int = 5,
    seed: int = 0,
) -> Experiment:
    """Split the rows first, before anything compares a column with the target."""
    table = table.reset_index(drop=True)
    if task == "regression":
        values = convert(table[target], "number").replace([np.inf, -np.inf], np.nan)
        classes: list[str] = []
        usable = values.notna()
    else:
        codes, names = pd.factorize(table[target], sort=True)
        values, classes = pd.Series(codes), [str(name) for name in names]
        usable = values >= 0
    without_target = int((~usable).sum())
    if values[usable].nunique() < 2:
        raise DatasetError(
            "constant_target", f"{target} needs at least two different values to predict."
        )

    times = _read_times(table[time_column], types[time_column].type) if time_column else None
    if times is not None:
        without_time = int((usable & times.isna()).sum())
        usable &= times.notna()
        if not pd.api.types.is_datetime64_any_dtype(times):
            # A row number or a year only says which row came first. It must not become an input
            # just because the rows are shuffled or a number is missing.
            leave_out = {time_column, *leave_out}
    else:
        without_time = 0

    features = prepare_features(table, types, {target, group_column, *leave_out})
    if features.empty:
        raise DatasetError("no_features", "No columns are left to learn from.")

    rows = np.flatnonzero(usable)
    groups = None
    if group_column:
        # A missing group is unknown, so each of those rows stands alone.
        alone = pd.Series([f"row {row}" for row in range(len(table))])
        groups = ("group " + table[group_column]).fillna(alone).to_numpy(dtype=object)[rows]
    split = split_rows(
        rows,
        values.iloc[rows],
        classification=task == "classification",
        duplicates=find_duplicates(features.assign(**{"\0target": values}).iloc[rows]),
        groups=groups,
        times=times.iloc[rows] if times is not None else None,
        n_folds=n_folds,
        seed=seed,
    )
    return Experiment(
        task=task,
        target_name=target,
        features=features,
        target=values.to_numpy(),
        classes=classes,
        split=split,
        rows_without_target=without_target,
        rows_without_time=without_time,
        times=times,
    )


def _read_times(column: pd.Series, column_type: str) -> pd.Series:
    """Read when each row happened. Dates work, and so do numbers such as 1, 2, 3 or a year."""
    for kind in ("date", "number") if column_type == "date" else ("number", "date"):
        times = convert(column, kind).replace([np.inf, -np.inf], np.nan)
        if times.notna().any():
            return times
    raise DatasetError("unreadable_time", f"{column.name} has no dates or numbers to order by.")


def default_models(task: Task, seed: int = 0) -> dict[str, object]:
    jobs = max(1, (os.cpu_count() or 2) - 1)  # leave one core free for the rest of the laptop
    trees = {"n_estimators": 200, "n_jobs": jobs, "random_state": seed}
    boosting = {**trees, "verbose": -1, "deterministic": True, "force_row_wise": True}
    if task == "regression":
        return {
            "baseline": DummyRegressor(),
            "linear": LinearRegression(),
            "random_forest": RandomForestRegressor(**trees),
            "lightgbm": LGBMRegressor(**boosting),
        }
    return {
        "baseline": DummyClassifier(),
        "logistic": LogisticRegression(max_iter=2000),
        "random_forest": RandomForestClassifier(**trees),
        "lightgbm": LGBMClassifier(**boosting),
    }


def cross_validate(
    experiment: Experiment,
    models: Mapping[str, object] | None = None,
    *,
    on_progress: Callable[[int, int], None] = lambda done, total: None,
    should_stop: Callable[[], bool] = lambda: False,
) -> list[ModelResult]:
    """Score every model on the same folds, best first. The test set is never touched."""
    models = models or default_models(experiment.task, experiment.split.seed)
    folds = experiment.split.folds
    total, done = len(models) * len(folds), 0
    results = []
    for name, model in models.items():
        result = ModelResult(name, [], [])
        for train, score in folds:
            if should_stop():
                raise Cancelled
            fitted = _fit(experiment, model, train)
            result.fold_scores.append(_score(experiment, fitted, score))
            result.train_scores.append(_score(experiment, fitted, train))
            done += 1
            on_progress(done, total)
        results.append(result)

    metric = experiment.main_metric
    sign = 1 if metric in LOWER_IS_BETTER else -1

    def rank(result: ModelResult) -> float:
        average = result.average(metric)
        return float("inf") if average is None else sign * average

    return sorted(results, key=rank)


def open_test_set(
    experiment: Experiment, name: str, model: object, *, again: bool = False
) -> tuple[object, dict[str, float | None]]:
    """Train on every development row, then score once on the locked rows.

    Choosing between models by their test scores would make the winner look better than it is.
    A second opening therefore needs `again=True`, and every opening is recorded.
    """
    if experiment.test_openings and not again:
        raise DatasetError(
            "test_set_already_opened",
            f"The test set was already used to check {experiment.test_openings[0]}. "
            "Using it again makes its score less trustworthy.",
        )
    experiment.test_openings.append(name)
    fitted = _fit(experiment, model, experiment.split.development)
    return fitted, _score(experiment, fitted, experiment.split.test)


def find_leakage_suspects(experiment: Experiment) -> list[dict]:
    """Find columns that predict the target almost perfectly alone, using training rows only.

    A high score is not proof. Only the user knows if the value exists at prediction time.
    """
    regression = experiment.task == "regression"
    tree = DecisionTreeRegressor if regression else DecisionTreeClassifier
    model = tree(max_depth=6, min_samples_leaf=5, random_state=0)
    metric = "r2" if regression else "roc_auc"
    suspects = []
    for name in experiment.features.columns:
        scores = []
        for train, score in experiment.split.folds:
            fitted = _fit(experiment, model, train, [name])
            scores.append(_score(experiment, fitted, score, [name]))
        average = _summary(scores, metric, np.mean)
        if average is not None and average >= SUSPECT_SCORE:
            suspects.append(
                {
                    "column": name,
                    "metric": metric,
                    "score": average,
                    "question": f"{name} predicts {experiment.target_name} almost perfectly on "
                    "its own. Would you know this value when you make a prediction?",
                }
            )
    return sorted(suspects, key=lambda suspect: -suspect["score"])


def _fit(experiment: Experiment, model, rows: np.ndarray, columns: list[str] | None = None):
    features = experiment.features if columns is None else experiment.features[columns]
    model = clone(model)
    if isinstance(model, RandomForestClassifier | RandomForestRegressor):
        model.n_estimators = max(1, min(model.n_estimators, FOREST_WORK // len(rows)))
    fitted = build_pipeline(features, model)
    fitted.fit(features.iloc[rows], experiment.target[rows])
    if isinstance(fitted["model"], RandomForestClassifier | RandomForestRegressor):
        # With several threads, a forest adds up its trees in a different order each time, which
        # changes the last digit. One thread gives exactly the same score on every run.
        fitted["model"].n_jobs = 1
    return fitted


def _score(
    experiment: Experiment, fitted, rows: np.ndarray, columns: list[str] | None = None
) -> dict[str, float | None]:
    features = experiment.features if columns is None else experiment.features[columns]
    truth, inputs = experiment.target[rows], features.iloc[rows]
    if experiment.task == "regression":
        guess = fitted.predict(inputs)
        return {
            "rmse": float(root_mean_squared_error(truth, guess)),
            "mae": float(mean_absolute_error(truth, guess)),
            "r2": float(r2_score(truth, guess)) if len(rows) > 1 else None,
        }
    chances = fitted.predict_proba(inputs)
    guess = chances.argmax(axis=1)
    numbers = np.arange(len(experiment.classes))
    return {
        "roc_auc": _roc_auc(truth, chances, numbers),
        "log_loss": float(log_loss(truth, chances, labels=numbers)),
        "accuracy": float(accuracy_score(truth, guess)),
        "macro_f1": float(f1_score(truth, guess, average="macro", zero_division=0)),
    }


def _roc_auc(truth, chances, numbers) -> float | None:
    if len(np.unique(truth)) < len(numbers):
        return None  # it is undefined when a class is absent from the scored rows
    if len(numbers) == 2:
        return float(roc_auc_score(truth, chances[:, 1]))
    return float(roc_auc_score(truth, chances, multi_class="ovr", labels=numbers))


def _summary(scores: list[dict], metric: str, how) -> float | None:
    values = [score[metric] for score in scores]
    return None if None in values else float(how(values))
