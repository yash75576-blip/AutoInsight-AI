"""Upload a file, look at it, correct its column types, and delete it."""

import shutil
import uuid
from pathlib import Path
from typing import Annotated, Literal

import pandas as pd
import pyarrow.parquet as pq
from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from autoinsight.api.describe import ACTIVE, describe_run
from autoinsight.api.errors import Problem, not_found
from autoinsight.engine.errors import DatasetError
from autoinsight.engine.loading import MAX_BYTES, load_csv
from autoinsight.engine.loading import Dataset as Table
from autoinsight.engine.profiling import profile
from autoinsight.engine.task import suggest_task
from autoinsight.engine.types import ColumnType, TypeGuess, infer_types
from autoinsight.examples.examples import recognise
from autoinsight.store.models import Dataset, Run
from autoinsight.store.store import Store

router = APIRouter()
PREVIEW_ROWS = 50


def get_store(request: Request) -> Store:
    return request.app.state.store


AppStore = Annotated[Store, Depends(get_store)]


class TypeChange(BaseModel):
    column: str
    type: ColumnType


class Suggestion(BaseModel):
    task: Literal["regression", "classification"]
    reason: str


@router.post("/datasets", status_code=201)
async def upload(request: Request, filename: str, store: AppStore) -> dict:
    """The request body is the file itself, so we can stop reading as soon as it is too large."""
    received = store.uploads / f"{uuid.uuid4()}.csv"
    try:
        size = 0
        with open(received, "wb") as file:
            async for part in request.stream():
                size += len(part)
                if size > MAX_BYTES:
                    limit = MAX_BYTES // 1024**2
                    raise DatasetError(
                        "file_too_large", f"This file is larger than the limit of {limit} MB."
                    )
                file.write(part)
        # Reading a large file takes many seconds. A thread keeps the app answering meanwhile.
        return await run_in_threadpool(save_dataset, store, received, Path(filename).name)
    finally:
        received.unlink(missing_ok=True)


def save_dataset(store: Store, path: Path, filename: str) -> dict:
    """Read a file, describe it, and keep both. The answer is its number."""
    with store.shared_folders:
        table = load_csv(path, store.datasets, filename)
        guesses = infer_types(table.table)
        description = profile(table, 0, guesses)  # the real number is added when it is read
        with store.session() as db, db.begin():
            dataset = Dataset(
                filename=filename,
                sha256=table.sha256,
                size_bytes=path.stat().st_size,
                n_rows=description["n_rows"],
                n_columns=description["n_columns"],
                profile=description,
                guesses={name: [guess.type, guess.reason] for name, guess in guesses.items()},
            )
            db.add(dataset)
            db.flush()
            return {"id": dataset.id}


@router.get("/datasets")
def list_datasets(store: AppStore) -> list[dict]:
    with store.session() as db:
        everything = selectinload(Dataset.runs).selectinload(Run.jobs)
        found = db.scalars(select(Dataset).options(everything).order_by(Dataset.id.desc()))
        return [
            {
                "id": dataset.id,
                "filename": dataset.filename,
                "n_rows": dataset.n_rows,
                "n_columns": dataset.n_columns,
                "uploaded_at": dataset.uploaded_at,
                "runs": [describe_run(store, db, run) for run in dataset.runs],
            }
            for dataset in found
        ]


@router.get("/datasets/{dataset_id}")
def get_dataset(dataset_id: int, store: AppStore) -> dict:
    with store.session() as db:
        return _describe(find_dataset(db, dataset_id))


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: int, store: AppStore) -> None:
    """Delete a file, with every run that used it."""
    with store.shared_folders:
        with store.writing() as db:
            dataset = find_dataset(db, dataset_id)
            refuse_if_working(dataset.runs)
            folders = [store.run_folder(run) for run in dataset.runs]
            same_file = select(Dataset.id).where(Dataset.sha256 == dataset.sha256)
            if len(db.scalars(same_file).all()) == 1:  # no other upload shares its folder
                folders.append(store.parquet(dataset).parent)
            db.delete(dataset)
        remove_folders(folders)


@router.get("/datasets/{dataset_id}/preview")
def preview(dataset_id: int, store: AppStore) -> dict:
    with store.session() as db:
        path = store.parquet(find_dataset(db, dataset_id))
    with pq.ParquetFile(path) as file:  # reads only the start of the file
        rows = next(file.iter_batches(batch_size=PREVIEW_ROWS)).to_pylist()
        names = file.schema_arrow.names
    return {"columns": names, "rows": [[row[name] for name in names] for row in rows]}


@router.patch("/datasets/{dataset_id}/columns")
def change_type(dataset_id: int, change: TypeChange, store: AppStore) -> dict:
    with store.session() as db:
        dataset = find_dataset(db, dataset_id)
        if change.column not in dataset.guesses:
            raise not_found("column")
        guessed, why = dataset.guesses[change.column]
        filename = dataset.filename
    reason = why if change.type == guessed else "You chose this type"
    text = read_column(store.parquet(dataset), change.column)
    # Only this column changes, so describe it alone. All 200,000 rows again would be slow.
    alone = Table(filename, dataset.sha256, "", "", text.to_frame(), store.parquet(dataset))
    fresh = profile(alone, 0, {change.column: TypeGuess(change.type, reason)})
    with store.session() as db, db.begin():
        dataset = find_dataset(db, dataset_id)
        dataset.profile = _replace_column(dataset.profile, change.column, fresh)
        return _describe(dataset)


@router.get("/datasets/{dataset_id}/task")
def suggest(dataset_id: int, target: str, store: AppStore) -> Suggestion:
    """Is predicting this column a regression or a classification?"""
    with store.session() as db:
        dataset = find_dataset(db, dataset_id)
        types = column_types(dataset)
    if target not in types:
        raise not_found("column")
    answer = suggest_task(read_column(store.parquet(dataset), target), types[target])
    return Suggestion(task=answer.task, reason=answer.reason)


def find_dataset(db: Session, dataset_id: int) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise not_found("dataset")
    return dataset


def refuse_if_working(runs: list[Run]) -> None:
    """The worker may be writing into a run's folder, so it has to stop before the folder goes."""
    for run in runs:
        if run.jobs[-1].status in ACTIVE:
            raise Problem(
                409,
                "busy",
                f"The run that predicts {run.settings['target']} is still working. Open it and "
                "cancel it first.",
            )


def remove_folders(folders: list[Path]) -> None:
    """Do this after the rows are gone. Then files that stay behind cannot confuse the app."""
    left = []
    for folder in folders:
        try:
            shutil.rmtree(folder)
        except FileNotFoundError:
            pass  # a run that was stopped early never made one
        except OSError:  # Windows does not delete a file that another program has open
            left.append(str(folder))
    if left:
        raise Problem(
            500,
            "files_left",
            "It is gone from the app, but some files could not be deleted. Another program may "
            f"have them open. You can delete this yourself: {', '.join(left)}",
        )


def column_types(dataset: Dataset) -> dict[str, str]:
    return {column["name"]: column["type"] for column in dataset.profile["columns"]}


def read_column(path: Path, name: str) -> pd.Series:
    return pd.read_parquet(path, columns=[name])[name]


def _describe(dataset: Dataset) -> dict:
    columns = [
        column | {"guessed_type": dataset.guesses[column["name"]][0]}
        for column in dataset.profile["columns"]
    ]
    return {
        **dataset.profile,
        "dataset_id": dataset.id,
        "columns": columns,
        "example": recognise(dataset.sha256),
    }


def _replace_column(old: dict, name: str, fresh: dict) -> dict:
    """Put one newly described column, and its warnings, into a saved profile."""
    columns = [fresh["columns"][0] if c["name"] == name else c for c in old["columns"]]
    kept = [w for w in old["warnings"] if w["column"] != name or w["code"] == "renamed_column"]
    warnings = kept + [w for w in fresh["warnings"] if w["column"] == name]
    place = {column["name"]: number for number, column in enumerate(columns)}
    first = ("duplicate_rows", "renamed_column")  # the engine lists these before the columns
    warnings.sort(key=lambda w: -1 if w["code"] in first else place[w["column"]])
    return {**old, "columns": columns, "warnings": warnings}
