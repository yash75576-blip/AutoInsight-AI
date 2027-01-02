"""Train, diagnose, and save everything to a folder, so nothing depends on a process staying alive.

The worker and the API are separate processes. They share file paths and settings, never Python
objects. Everything a screen or report shows comes from two files: results.json, which never
changes once written, and test_set.json, which records every opening of the locked rows.
docs/run-format.md describes both.
"""

import hashlib
import json
import math
import platform
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from autoinsight.engine.diagnostics import ALPHA, diagnose
from autoinsight.engine.errors import DatasetError
from autoinsight.engine.loading import _save
from autoinsight.engine.splits import Split
from autoinsight.engine.training import (
    LOWER_IS_BETTER,
    Cancelled,
    Experiment,
    ModelResult,
    Task,
    create_experiment,
    cross_validate,
    default_models,
    find_leakage_suspects,
    open_test_set,
)
from autoinsight.engine.types import TypeGuess

LIBRARIES = ("lightgbm", "numpy", "pandas", "scikit-learn", "scipy", "statsmodels")


@dataclass(frozen=True)
class RunSettings:
    """Every choice the user made. The same settings and file always give the same scores."""

    target: str
    task: Task
    types: dict[str, str]  # the type of every column, after the user's corrections
    group_column: str | None = None
    time_column: str | None = None
    leave_out: list[str] = field(default_factory=list)
    n_folds: int = 5
    seed: int = 0


def load_experiment(parquet_path: Path | str, settings: RunSettings) -> Experiment:
    """Use this with `find_leakage_suspects` to question the user before a run starts."""
    return create_experiment(
        pd.read_parquet(parquet_path),
        {name: TypeGuess(kind, "Saved with the run") for name, kind in settings.types.items()},
        settings.target,
        settings.task,
        group_column=settings.group_column,
        time_column=settings.time_column,
        leave_out=set(settings.leave_out),
        n_folds=settings.n_folds,
        seed=settings.seed,
    )


def run(
    parquet_path: Path | str,
    settings: RunSettings,
    folder: Path | str,
    *,
    alpha: float = ALPHA,
    on_progress: Callable[[int, int], None] = lambda done, total: None,
    should_stop: Callable[[], bool] = lambda: False,
) -> dict:
    """Compare the models, check the data, and save the results in `folder`.

    results.json is written last, so a folder without it belongs to a run that did not finish.
    The test set stays locked. `parquet_path` must be the file that `load_csv` saved.
    `alpha` is how strict the diagnosis is, as in `diagnose`.
    """
    folder = Path(folder)
    if (folder / "results.json").exists():
        raise FileExistsError(f"{folder} holds a finished run. Use a new folder.")
    folder.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()

    experiment = load_experiment(parquet_path, settings)
    suspects = find_leakage_suspects(experiment)
    leaderboard = cross_validate(experiment, on_progress=on_progress, should_stop=should_stop)
    if should_stop():
        raise Cancelled
    diagnosis, no_diagnosis = None, None
    try:
        diagnosis = diagnose(experiment, alpha=alpha).to_dict()
    except DatasetError as error:  # the models are still worth showing
        no_diagnosis = {"code": error.code, "message": error.message}
    if should_stop():
        raise Cancelled

    split = experiment.split
    record = {
        "dataset_sha256": _dataset_id(parquet_path),
        "settings": asdict(settings),
        "classes": experiment.classes,
        "inputs": list(experiment.features.columns),
        "rows": {
            "development": len(split.development),
            "test": len(split.test),
            "without_target": experiment.rows_without_target,
            "without_time": experiment.rows_without_time,
        },
        "split": split.kind,
        "main_metric": experiment.main_metric,
        "lower_is_better": experiment.main_metric in LOWER_IS_BETTER,
        "leaderboard": [_describe(result) for result in leaderboard],
        "leakage_suspects": suspects,
        "diagnosis": diagnosis,
        "no_diagnosis": no_diagnosis,
        "seconds": round(time.perf_counter() - start, 1),
        "versions": {"python": platform.python_version()}
        | {library: version(library) for library in LIBRARIES},
    }
    record = _json_ready(record)
    table = _split_table(split)
    _save(folder / "folds.parquet", lambda target: table.to_parquet(target, index=False))
    _write_json(folder / "results.json", record)
    return record


def open_saved_test_set(
    folder: Path | str, parquet_path: Path | str, name: str, *, again: bool = False
) -> dict:
    """Score one model from a finished run on the locked rows, and save the trained model.

    The lock is a file, so it holds after a restart. Opening the test set again needs
    `again=True`, and every opening stays on record.
    """
    folder = Path(folder)
    results = json.loads((folder / "results.json").read_text("utf-8"))
    if _dataset_id(parquet_path) != results["dataset_sha256"]:
        raise ValueError("This run used a different dataset.")
    history = folder / "test_set.json"
    openings = json.loads(history.read_text("utf-8"))["openings"] if history.exists() else []

    settings = RunSettings(**results["settings"])
    experiment = load_experiment(parquet_path, settings)
    # Use the saved rows. A later library version might split the same table differently.
    experiment = replace(
        experiment,
        split=_read_split(folder / "folds.parquet", experiment.split),
        test_openings=[opening["model"] for opening in openings],
    )
    model = default_models(settings.task, settings.seed)[name]
    fitted, scores = open_test_set(experiment, name, model, again=again)

    pipeline = folder / f"{name}.joblib"
    _save(pipeline, lambda target: joblib.dump(fitted, target))
    opening = {
        "model": name,
        "opened_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "scores": scores,
        "model_file": pipeline.name,
        "model_sha256": hashlib.sha256(pipeline.read_bytes()).hexdigest(),
    }
    # Nobody sees the scores before this line, so a crash above does not use up the one opening.
    record = _json_ready({"openings": [*openings, opening]})
    _write_json(history, record)
    return record


def _dataset_id(parquet_path: Path | str) -> str:
    """`load_csv` names each dataset's folder after the SHA-256 of the uploaded file."""
    return Path(parquet_path).resolve().parent.name


def _describe(result: ModelResult) -> dict:
    metrics = list(result.fold_scores[0])
    on_training_rows = ModelResult(result.name, result.train_scores, [])
    return {
        "model": result.name,
        "average": {metric: result.average(metric) for metric in metrics},
        "spread": {metric: result.spread(metric) for metric in metrics},
        "training_average": {metric: on_training_rows.average(metric) for metric in metrics},
        "folds": result.fold_scores,
    }


def _split_table(split: Split) -> pd.DataFrame:
    """One line per row used: whether it is locked, and what it does in each fold."""
    rows = np.union1d(split.development, split.test)
    table = pd.DataFrame({"row": rows, "locked": np.isin(rows, split.test)})
    for number, (train, score) in enumerate(split.folds, start=1):
        table[f"fold_{number}"] = np.select(
            [np.isin(rows, train), np.isin(rows, score)], ["train", "score"], "unused"
        )
    return table


def _read_split(path: Path, rebuilt: Split) -> Split:
    table = pd.read_parquet(path)
    rows = table["row"].to_numpy()
    folds = [
        (rows[table[name] == "train"], rows[table[name] == "score"])
        for name in table.columns
        if name.startswith("fold_")
    ]
    return replace(rebuilt, test=rows[table["locked"]], folds=folds)


def _json_ready(value):
    """JSON has no NaN or infinity, so a number that cannot be calculated becomes null."""
    if isinstance(value, Mapping):
        return {key: _json_ready(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_json_ready(item) for item in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _write_json(path: Path, record: dict) -> None:
    text = json.dumps(record, indent=2, ensure_ascii=False, allow_nan=False)
    _save(path, lambda target: target.write_text(text + "\n", "utf-8"))
