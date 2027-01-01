import numpy as np
import pandas as pd
import pytest
from sklearn import datasets
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import accuracy_score, r2_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from autoinsight.engine import training
from autoinsight.engine.errors import DatasetError
from autoinsight.engine.loading import load_csv
from autoinsight.engine.training import Cancelled, create_experiment, cross_validate
from autoinsight.engine.types import TypeGuess, infer_types

DATASETS = {
    "iris": (datasets.load_iris, "classification"),
    "wine": (datasets.load_wine, "classification"),
    "breast_cancer": (datasets.load_breast_cancer, "classification"),
    "digits": (datasets.load_digits, "classification"),
    "diabetes": (datasets.load_diabetes, "regression"),
}


def load(name, tmp_path):
    loader, task = DATASETS[name]
    data = loader(as_frame=True)
    path = tmp_path / f"{name}.csv"
    data.frame.to_csv(path, index=False)
    table = load_csv(path, tmp_path).table
    return data, task, create_experiment(table, infer_types(table), "target", task)


@pytest.mark.parametrize("name", DATASETS)
def test_matches_a_hand_written_pipeline(name, tmp_path):
    """Going through our CSV, types and pipeline must not change the score."""
    data, task, experiment = load(name, tmp_path)
    simple = LinearRegression() if task == "regression" else LogisticRegression(max_iter=2000)
    metric, measure = ("r2", r2_score) if task == "regression" else ("accuracy", accuracy_score)
    ours = cross_validate(experiment, {"simple": simple})[0]

    inputs, target = data.data.to_numpy(float), data.target.to_numpy()
    for (train, score), scores in zip(experiment.split.folds, ours.fold_scores, strict=True):
        by_hand = make_pipeline(StandardScaler(), simple).fit(inputs[train], target[train])
        expected = measure(target[score], by_hand.predict(inputs[score]))
        assert scores[metric] == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize("name", ["iris", "diabetes"])
def test_same_data_and_seed_give_identical_scores(name, tmp_path):
    first = cross_validate(load(name, tmp_path)[2])
    second = cross_validate(load(name, tmp_path)[2])
    assert first == second


@pytest.mark.parametrize(("work", "trees"), [(4_000_000, 200), (353 * 30, 30), (10, 1)])
def test_bigger_tables_get_fewer_trees(work, trees, tmp_path, monkeypatch):
    monkeypatch.setattr(training, "FOREST_WORK", work)
    experiment = load("diabetes", tmp_path)[2]  # 353 development rows
    forest = training.default_models("regression")["random_forest"]
    fitted, _ = training.open_test_set(experiment, "random_forest", forest)
    assert len(fitted["model"].estimators_) == trees
    assert forest.n_estimators == 200  # the caller's model is left alone


def test_leaderboard_order_and_progress(tmp_path):
    steps = []
    results = cross_validate(
        load("diabetes", tmp_path)[2], on_progress=lambda done, total: steps.append((done, total))
    )
    averages = [result.average("rmse") for result in results]
    assert averages == sorted(averages)
    assert results[-1].name == "baseline"
    assert all(result.spread("rmse") > 0 for result in results)
    assert steps == [(number, 20) for number in range(1, 21)]


def test_cancel(tmp_path):
    answers = iter([False, False, True])
    with pytest.raises(Cancelled):
        cross_validate(load("iris", tmp_path)[2], should_stop=lambda: next(answers))


def frame(**columns):
    return pd.DataFrame(columns).astype("str")


def test_rows_without_a_target_are_left_out_and_counted():
    table = frame(x=np.arange(100) * 1.5, y=["a", "b"] * 50)
    table.loc[:9, "y"] = None
    experiment = create_experiment(table, infer_types(table), "y", "classification")
    assert experiment.rows_without_target == 10
    used = set(experiment.split.development) | set(experiment.split.test)
    assert used == set(range(10, 100))


def test_time_split_uses_the_date_column():
    days = pd.date_range("2025-01-01", periods=120).strftime("%d/%m/%Y")
    table = frame(day=days[::-1], x=np.arange(120) * 0.5, y=np.arange(120) * 2.5)
    experiment = create_experiment(table, infer_types(table), "y", "regression", time_column="day")
    assert set(experiment.split.test) == set(range(24))  # the latest dates come first here
    assert {"day (days)", "day (month)", "day (weekday)"} <= set(experiment.features.columns)
    assert all(result.average("rmse") is not None for result in cross_validate(experiment))


@pytest.mark.parametrize("first", [1, 1900])  # row numbers, then years
def test_time_can_be_numbered(first):
    numbers = np.random.default_rng(0).permutation(100) + first
    table = frame(step=numbers.astype(str), x=np.arange(100.0) % 9, y=np.arange(100) % 7)
    experiment = create_experiment(table, infer_types(table), "y", "regression", time_column="step")
    split = experiment.split
    assert max(numbers[split.development]) < min(numbers[split.test])


@pytest.mark.parametrize("rows", ["in order", "shuffled", "with gaps"])
def test_a_numbered_time_column_is_never_an_input(rows):
    steps = np.arange(1, 101)
    if rows == "shuffled":
        steps = np.random.default_rng(0).permutation(steps)
    elif rows == "with gaps":
        steps = steps * 3
    table = frame(step=steps, x=np.arange(100.0) % 9, y=np.arange(100) % 7)
    experiment = create_experiment(
        table.astype(str), infer_types(table.astype(str)), "y", "regression", time_column="step"
    )
    assert list(experiment.features) == ["x"]


def test_time_that_cannot_be_ordered_is_refused():
    table = frame(step=["early", "late"] * 50, x=np.arange(100.0), y=np.arange(100) % 7)
    with pytest.raises(DatasetError, match="no dates or numbers"):
        create_experiment(table, infer_types(table), "y", "regression", time_column="step")


def test_unseen_and_missing_values_do_not_break_scoring():
    rng = np.random.default_rng(0)
    table = frame(
        city=[f"town{i % 45}" for i in range(300)], empty=[None] * 300, y=rng.normal(size=300)
    )
    table["empty"] = None
    types = infer_types(table) | {"empty": TypeGuess("number", "chosen")}
    results = cross_validate(create_experiment(table.astype("str"), types, "y", "regression"))
    assert len(results) == 4


def test_nothing_to_learn_from():
    table = frame(id=range(100), y=["a", "b"] * 50)
    with pytest.raises(DatasetError) as error:
        create_experiment(table, infer_types(table), "y", "classification")
    assert error.value.code == "no_features"
