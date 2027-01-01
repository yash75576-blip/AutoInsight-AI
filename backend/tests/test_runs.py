import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from autoinsight.engine.diagnostics import diagnose
from autoinsight.engine.errors import DatasetError
from autoinsight.engine.loading import load_csv
from autoinsight.engine.runs import RunSettings, load_experiment, open_saved_test_set, run
from autoinsight.engine.training import Cancelled, cross_validate, default_models, open_test_set
from autoinsight.engine.types import infer_types

EXAMPLES = Path(__file__).parents[2] / "docs"


def houses(n=300):
    """Made-up houses whose price bends upwards with area."""
    rng = np.random.default_rng(0)
    area = rng.uniform(40, 200, n).round(1)
    table = pd.DataFrame(
        {
            "house_id": np.arange(1, n + 1),
            "area": area,
            "city": rng.choice(["Pune", "Delhi", "Mysuru"], n),
            "sold_on": pd.date_range("2024-01-01", periods=n).strftime("%Y-%m-%d"),
            "price": (area**2 / 50 + rng.normal(0, 15, n) + 100).round(1),
        }
    )
    table["costly"] = np.where(table["price"] > 400, "yes", "no")
    table.loc[:4, "price"] = None
    return table


@pytest.fixture
def saved(tmp_path):
    path = tmp_path / "houses.csv"
    houses().to_csv(path, index=False)
    dataset = load_csv(path, tmp_path / "datasets")
    types = {name: guess.type for name, guess in infer_types(dataset.table).items()}
    settings = RunSettings("price", "regression", types, leave_out=["costly", "sold_on"])
    return dataset, settings, tmp_path / "runs" / "1"


def strict_json(path):
    def refuse(constant):
        raise AssertionError(f"{constant} is not valid JSON")

    return json.loads(path.read_text("utf-8"), parse_constant=refuse)


def test_the_saved_file_says_what_the_engine_found(saved):
    dataset, settings, folder = saved
    record = run(dataset.parquet_path, settings, folder)
    assert strict_json(folder / "results.json") == record

    experiment = load_experiment(dataset.parquet_path, settings)
    results = cross_validate(experiment)
    assert [row["model"] for row in record["leaderboard"]] == [r.name for r in results]
    assert [row["folds"] for row in record["leaderboard"]] == [r.fold_scores for r in results]
    assert record["diagnosis"] == json.loads(json.dumps(diagnose(experiment).to_dict()))
    assert record["diagnosis"]["root_cause"] == "shape"
    assert record["rows"] == {
        "development": 236,
        "test": 59,
        "without_target": 5,
        "without_time": 0,
    }
    assert record["inputs"] == ["area", "city"]
    assert record["dataset_sha256"] == dataset.sha256


@pytest.mark.parametrize("options", [{}, {"time_column": "sold_on"}, {"group_column": "city"}])
def test_saved_rows_match_the_split(saved, options):
    dataset, settings, folder = saved
    if "group_column" in options:
        # Three cities are too few groups, so make more of them.
        table = dataset.table.assign(city=[f"town {number % 30}" for number in range(300)])
        table.to_parquet(dataset.parquet_path)
    settings = replace(settings, **options)
    run(dataset.parquet_path, settings, folder)
    split = load_experiment(dataset.parquet_path, settings).split
    table = pd.read_parquet(folder / "folds.parquet")
    assert set(table["row"][table["locked"]]) == set(split.test)
    for number, (train, score) in enumerate(split.folds, start=1):
        assert set(table["row"][table[f"fold_{number}"] == "train"]) == set(train)
        assert set(table["row"][table[f"fold_{number}"] == "score"]) == set(score)


def test_the_lock_survives_a_restart(saved):
    """Nothing is kept in memory between these calls, just as if the app had restarted."""
    dataset, settings, folder = saved
    run(dataset.parquet_path, settings, folder)
    before = (folder / "results.json").read_bytes()
    first = open_saved_test_set(folder, dataset.parquet_path, "linear")

    experiment = load_experiment(dataset.parquet_path, settings)
    _, expected = open_test_set(experiment, "linear", default_models("regression")["linear"])
    assert first["openings"][0]["scores"] == pytest.approx(expected)

    with pytest.raises(DatasetError) as error:
        open_saved_test_set(folder, dataset.parquet_path, "lightgbm")
    assert error.value.code == "test_set_already_opened"
    assert strict_json(folder / "test_set.json") == first

    second = open_saved_test_set(folder, dataset.parquet_path, "lightgbm", again=True)
    assert [opening["model"] for opening in second["openings"]] == ["linear", "lightgbm"]
    assert second["openings"][0] == first["openings"][0]
    assert (folder / "results.json").read_bytes() == before


def test_opening_uses_the_saved_rows(saved, monkeypatch):
    """A new library version could split the table differently. The locked rows must not move."""
    dataset, settings, folder = saved
    run(dataset.parquet_path, settings, folder)
    locked = load_experiment(dataset.parquet_path, settings).split.test
    used = []

    def spy(experiment, *args, **options):
        used.append(experiment.split)
        return open_test_set(experiment, *args, **options)

    def other_split(path, settings):
        return load_experiment(path, replace(settings, seed=99))

    monkeypatch.setattr("autoinsight.engine.runs.open_test_set", spy)
    monkeypatch.setattr("autoinsight.engine.runs.load_experiment", other_split)
    open_saved_test_set(folder, dataset.parquet_path, "linear")
    assert set(used[0].test) == set(locked)
    assert not set(used[0].development) & set(locked)


def test_a_failed_opening_does_not_use_up_the_lock(saved, monkeypatch):
    dataset, settings, folder = saved
    run(dataset.parquet_path, settings, folder)
    with monkeypatch.context() as patch:
        patch.setattr("joblib.dump", lambda *_: (_ for _ in ()).throw(OSError("disk full")))
        with pytest.raises(OSError, match="disk full"):
            open_saved_test_set(folder, dataset.parquet_path, "linear")
    assert len(open_saved_test_set(folder, dataset.parquet_path, "linear")["openings"]) == 1


def test_finished_runs_never_change_and_stopped_runs_can_restart(saved):
    dataset, settings, folder = saved
    with pytest.raises(Cancelled):
        run(dataset.parquet_path, settings, folder, should_stop=lambda: True)
    assert not (folder / "results.json").exists()
    run(dataset.parquet_path, settings, folder)
    with pytest.raises(FileExistsError):
        run(dataset.parquet_path, settings, folder)


def test_another_dataset_is_refused(saved, tmp_path):
    dataset, settings, folder = saved
    run(dataset.parquet_path, settings, folder)
    other = tmp_path / "other.csv"
    houses(200).to_csv(other, index=False)
    with pytest.raises(ValueError, match="different dataset"):
        open_saved_test_set(folder, load_csv(other, tmp_path / "datasets").parquet_path, "linear")


def test_models_are_kept_when_the_checks_cannot_run(saved):
    dataset, settings, folder = saved
    settings = replace(
        settings, target="costly", task="classification", leave_out=["price", "sold_on"]
    )
    record = run(dataset.parquet_path, settings, folder)
    assert record["classes"] == ["no", "yes"]
    assert record["main_metric"] == "roc_auc" and not record["lower_is_better"]
    assert record["diagnosis"] is None
    assert record["no_diagnosis"]["code"] == "not_regression"
    assert [suspect["column"] for suspect in record["leakage_suspects"]] == ["area"]


def shape_of(value):
    """The keys and kinds of value, without the values themselves."""
    if isinstance(value, dict):
        return {key: shape_of(item) for key, item in value.items()}
    if isinstance(value, list):
        return [shape_of(value[0])] if value else []
    return type(value).__name__


def test_the_examples_for_the_app_match_the_engine(saved):
    """If this fails, the format changed. Tell Person B, then update both examples."""
    dataset, settings, folder = saved
    settings = replace(settings, n_folds=3)
    record = run(dataset.parquet_path, settings, folder)
    opening = open_saved_test_set(folder, dataset.parquet_path, "linear")
    assert shape_of(strict_json(EXAMPLES / "run-example.json")) == shape_of(record)
    assert shape_of(strict_json(EXAMPLES / "test-set-example.json")) == shape_of(opening)
