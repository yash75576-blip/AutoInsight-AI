"""Prove that rows being scored never influence training."""

import numpy as np
import pandas as pd
import pytest
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from autoinsight.engine import training
from autoinsight.engine.training import (
    create_experiment,
    cross_validate,
    default_models,
    find_leakage_suspects,
    open_test_set,
)
from autoinsight.engine.types import infer_types


def experiment_from(columns, target="y", task="classification", **options):
    table = pd.DataFrame(columns).map(lambda value: None if pd.isna(value) else str(value))
    table = table.astype("str")
    return create_experiment(table, infer_types(table), target, task, **options)


def mixed_table(n=200, seed=0):
    rng = np.random.default_rng(seed)
    size = rng.normal(size=n)
    missing = rng.random(n) < 0.1
    return {
        "size": [None if gone else value for gone, value in zip(missing, size, strict=True)],
        "city": rng.choice(["Pune", "Delhi", "Mysuru"], n),
        "y": np.where(size + rng.normal(size=n) > 0, "yes", "no"),
    }


class Spy(BaseEstimator, TransformerMixin):
    """A preprocessing step that changes nothing and records the rows it learns from."""

    seen: list = []

    def fit(self, X, y=None):
        Spy.seen.append(X)
        self.fitted_ = True
        return self

    def transform(self, X):
        return X


def test_preprocessing_learns_from_training_rows_only(monkeypatch):
    """Watch the real pipeline, with the scaler replaced by a spy."""
    from autoinsight.engine import preprocessing

    monkeypatch.setattr(preprocessing, "StandardScaler", Spy)
    Spy.seen = []
    n = 200
    table = {"row_number": np.arange(n) * 2 + 0.5, "y": ["a", "b"] * (n // 2)}
    experiment = experiment_from(table)
    cross_validate(experiment, {"model": LogisticRegression()})

    assert len(Spy.seen) == len(experiment.split.folds)
    for values, (train, _) in zip(Spy.seen, experiment.split.folds, strict=True):
        assert sorted((values[:, 0] - 0.5) / 2) == sorted(train)


@pytest.mark.parametrize("task", ["classification", "regression"])
def test_changing_scored_rows_does_not_change_the_model(task):
    """Spoil every row the model must not see. Its predictions have to stay the same."""
    table = mixed_table()
    if task == "regression":
        table["y"] = np.random.default_rng(1).normal(size=200)
    experiment = experiment_from(table, task=task)
    train, score = experiment.split.folds[0]
    hidden = np.concatenate([score, experiment.split.test])

    for model in default_models(task).values():
        before = training._fit(experiment, model, train).predict(experiment.features.iloc[train])
        spoiled = experiment_from(table, task=task)
        spoiled.features.loc[hidden, "size"] = 1e9
        spoiled.features.loc[hidden, "city"] = "Atlantis"
        spoiled.target = spoiled.target.copy()
        spoiled.target[hidden] = spoiled.target[hidden][::-1]
        after = training._fit(spoiled, model, train).predict(experiment.features.iloc[train])
        np.testing.assert_array_equal(before, after)


def noise(n=100, width=1500):
    rng = np.random.default_rng(0)
    columns = {f"x{number}": rng.normal(size=n) for number in range(width)}
    return columns | {"y": ["a", "b"] * (n // 2)}


def test_planted_leak_is_visible_outside_the_pipeline_and_gone_inside():
    """Choosing columns on pure noise: honest accuracy is 50%."""
    table = noise()
    honest = make_pipeline(SelectKBest(f_classif, k=20), LogisticRegression())
    inside = cross_validate(experiment_from(table), {"model": honest})[0].average("accuracy")
    assert 0.3 < inside < 0.7

    everything = experiment_from(table)
    chosen = SelectKBest(f_classif, k=20).fit(everything.features, everything.target)
    names = [*everything.features.columns[chosen.get_support()], "y"]
    leaky = experiment_from({name: table[name] for name in names})
    outside = cross_validate(leaky, {"model": LogisticRegression()})[0].average("accuracy")
    assert outside > 0.8, "the planted leak should be easy to see, or this test proves nothing"


def test_all_models_score_near_chance_on_noise():
    rng = np.random.default_rng(3)
    n = 3000  # with 400 rows, chance alone moves the average by about 0.05
    table = {f"x{i}": rng.normal(size=n) for i in range(5)}
    table |= {"city": rng.choice(list("abcdef"), n), "y": rng.choice(["p", "q"], n)}
    for result in cross_validate(experiment_from(table)):
        assert result.average("roc_auc") == pytest.approx(0.5, abs=0.08), result.name


def test_copied_rows_do_not_help():
    """Random answers, each row present 4 times. Memorising copies would score near 100%."""
    rng = np.random.default_rng(4)
    table = {"x": np.tile(rng.normal(size=150), 4), "y": np.tile(rng.choice(["p", "q"], 150), 4)}
    for result in cross_validate(experiment_from(table)):
        assert result.average("accuracy") < 0.65, result.name


def test_copies_are_found_even_when_an_id_differs():
    table = {"id": np.arange(200), "x": np.repeat(np.arange(100) + 0.5, 2), "y": ["a"] * 200}
    table["y"] = np.repeat(["a", "b"], 2).tolist() * 50
    experiment = experiment_from(table)
    assert list(experiment.features.columns) == ["x"]
    for train, score in experiment.split.folds:
        assert not set(train // 2) & set(score // 2)


def test_group_column_is_kept_together_and_not_used_as_a_feature():
    rng = np.random.default_rng(5)
    table = {"shop": rng.integers(0, 40, 400), "x": rng.normal(size=400)}
    table["y"] = rng.choice(["a", "b"], 400)
    experiment = experiment_from(table, group_column="shop")
    assert list(experiment.features.columns) == ["x"]
    for train, score in experiment.split.folds:
        assert not set(table["shop"][train]) & set(table["shop"][score])


def test_test_set_opens_once_and_every_opening_is_recorded():
    experiment = experiment_from(mixed_table())
    _, scores = open_test_set(experiment, "logistic", LogisticRegression())
    assert 0 <= scores["roc_auc"] <= 1
    with pytest.raises(training.DatasetError) as error:
        open_test_set(experiment, "other", LogisticRegression())
    assert error.value.code == "test_set_already_opened"
    open_test_set(experiment, "other", LogisticRegression(), again=True)
    assert experiment.test_openings == ["logistic", "other"]


@pytest.mark.parametrize("task", ["classification", "regression"])
def test_leakage_suspects(task):
    rng = np.random.default_rng(6)
    n = 400
    useful = rng.normal(size=n)
    amount = useful + rng.normal(size=n)
    target = np.where(amount > 0, "yes", "no") if task == "classification" else amount
    table = {"useful": useful, "refund": amount * 2 + 0.001 * rng.normal(size=n), "y": target}
    suspects = find_leakage_suspects(experiment_from(table, task=task))
    assert [suspect["column"] for suspect in suspects] == ["refund"]
    assert "Would you know this value" in suspects[0]["question"]
