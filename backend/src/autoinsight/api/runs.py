"""Start a run, follow it, answer its questions, read its results, and delete it."""

import time
from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import update
from sqlalchemy.orm import Session

from autoinsight import names
from autoinsight.api.datasets import (
    AppStore,
    column_types,
    find_dataset,
    refuse_if_working,
    remove_folders,
)
from autoinsight.api.describe import ACTIVE, describe_run, read_result, run_state
from autoinsight.api.errors import Problem, not_found
from autoinsight.engine.runs import RunSettings
from autoinsight.engine.training import default_models
from autoinsight.report.report import build_report
from autoinsight.store.models import Job, Run
from autoinsight.store.store import Store
from autoinsight.summary import summarize

router = APIRouter()


class NewRun(BaseModel):
    target: str
    task: Literal["regression", "classification"]
    split: Literal["random", "group", "time"] = "random"
    split_column: str | None = None  # the group or the time
    leave_out: list[str] = []
    n_folds: int = Field(default=5, ge=3, le=10)


class Answers(BaseModel):
    """For each suspect: would you know this value when you make a prediction?"""

    known: dict[str, bool]


class Opening(BaseModel):
    model: str
    again: bool = False


@router.post("/datasets/{dataset_id}/runs", status_code=201)
def start(dataset_id: int, wanted: NewRun, store: AppStore) -> dict:
    with store.session() as db, db.begin():
        dataset = find_dataset(db, dataset_id)
        types = column_types(dataset)
        _check(wanted, types)
        settings = RunSettings(
            target=wanted.target,
            task=wanted.task,
            types=types,
            group_column=wanted.split_column if wanted.split == "group" else None,
            time_column=wanted.split_column if wanted.split == "time" else None,
            leave_out=wanted.leave_out,
            n_folds=wanted.n_folds,
        )
        run = Run(dataset=dataset, settings=asdict(settings), jobs=[Job(kind="check")])
        db.add(run)
        db.flush()
        return describe_run(store, db, run)


@router.get("/runs/{run_id}")
def get_run(run_id: int, store: AppStore) -> dict:
    with store.session() as db:
        return describe_run(store, db, _find(db, run_id))


@router.delete("/runs/{run_id}", status_code=204)
def delete_run(run_id: int, store: AppStore) -> None:
    """Delete a run with its results. The file it used stays."""
    with store.writing() as db:
        run = _find(db, run_id)
        refuse_if_working([run])
        db.delete(run)
    remove_folders([store.run_folder(run)])


@router.post("/runs/{run_id}/answers")
def answer(run_id: int, answers: Answers, store: AppStore) -> dict:
    """Leave out what the user would not know when predicting, then train."""
    with store.session() as db, db.begin():
        run = _find(db, run_id)
        if run_state(store, run) != "questions":
            raise Problem(409, "no_questions", "This run is not waiting for answers.")
        suspects = {suspect["column"] for suspect in run.suspects}
        if set(answers.known) != suspects:
            raise Problem(422, "missing_answer", "Answer the question about every column.")
        # A date becomes several inputs, such as "sold_on (month)". They leave together.
        types = run.settings["types"]
        unknown = {
            name if name in types else name.rpartition(" (")[0]
            for name, known in answers.known.items()
            if not known
        }
        leave_out = list(dict.fromkeys([*run.settings["leave_out"], *sorted(unknown)]))
        run.settings = {**run.settings, "leave_out": leave_out}
        run.answers = answers.known
        run.jobs.append(Job(kind="train"))
        db.flush()
        return describe_run(store, db, run)


@router.post("/runs/{run_id}/cancel")
def cancel(run_id: int, store: AppStore) -> dict:
    with store.session() as db, db.begin():
        run = _find(db, run_id)
        job = run.jobs[-1].id
        # The worker may take the job at this very moment, so each change checks the status again.
        stopped = db.execute(
            update(Job)
            .where(Job.id == job, Job.status == "queued")
            .values(status="cancelled", finished_at=time.time())
        )
        if not stopped.rowcount:
            db.execute(
                update(Job)
                .where(Job.id == job, Job.status == "running")
                .values(cancel_requested=True)
            )
        db.expire_all()
        return describe_run(store, db, run)


@router.post("/runs/{run_id}/retry")
def retry(run_id: int, store: AppStore) -> dict:
    """Do the last step again, after it failed or was cancelled."""
    with store.session() as db, db.begin():
        run = _find(db, run_id)
        last = run.jobs[-1]
        if last.status not in ("failed", "cancelled"):
            raise Problem(409, "nothing_to_retry", "There is nothing to start again.")
        run.jobs.append(Job(kind=last.kind, model=last.model, again=last.again))
        db.flush()
        return describe_run(store, db, run)


@router.post("/runs/{run_id}/test-set")
def open_test_set(run_id: int, opening: Opening, store: AppStore) -> dict:
    with store.session() as db, db.begin():
        run = _find(db, run_id)
        if run_state(store, run) != "finished":
            raise Problem(409, "not_finished", "Wait until the models have been compared.")
        if run.jobs[-1].status in ACTIVE:
            raise Problem(409, "busy", "The test set is being opened already.")
        if opening.model not in default_models(run.settings["task"]):
            raise not_found("model")
        if read_result(store, run, "test_set.json") and not opening.again:
            raise Problem(
                409,
                "test_set_already_opened",
                "The test set was already opened. Opening it again makes its score less "
                "trustworthy.",
            )
        run.jobs.append(Job(kind="open_test", model=opening.model, again=opening.again))
        db.flush()
        return describe_run(store, db, run)


@router.get("/runs/{run_id}/results")
def get_results(run_id: int, store: AppStore) -> dict:
    with store.session() as db:
        run = _find(db, run_id)
        results = _finished_results(store, run)
        test_set = read_result(store, run, "test_set.json")
    return {
        "summary": summarize(results, test_set, run.answers),
        "results": results,
        "test_set": test_set,
        "names": names.for_screens(),
    }


@router.get("/runs/{run_id}/report", response_class=HTMLResponse)
def get_report(run_id: int, store: AppStore, download: bool = False) -> HTMLResponse:
    with store.session() as db:
        run = _find(db, run_id)
        results = _finished_results(store, run)
        page = build_report(run, results, read_result(store, run, "test_set.json"))
    headers = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"}
    if download:
        name = f"autoinsight-report-{run.id}.html"
        headers["Content-Disposition"] = f'attachment; filename="{name}"'
    return HTMLResponse(page, headers=headers)


def _check(wanted: NewRun, types: dict[str, str]) -> None:
    for name in [wanted.target, *wanted.leave_out]:
        if name not in types:
            raise Problem(422, "unknown_column", f"There is no column called {name}.")
    if wanted.task == "regression" and types[wanted.target] != "number":
        raise Problem(
            422,
            "target_is_not_a_number",
            f"Regression predicts a number, and {wanted.target} is not one. Choose "
            "classification, or change the column's type.",
        )
    if wanted.split == "random":
        return
    if wanted.split_column not in types:
        raise Problem(422, "no_split_column", f"Choose the column that holds the {wanted.split}.")
    if wanted.split_column == wanted.target:
        raise Problem(
            422, "split_by_target", "The column you want to predict cannot also split the rows."
        )


def _find(db: Session, run_id: int) -> Run:
    run = db.get(Run, run_id)
    if run is None:
        raise not_found("run")
    return run


def _finished_results(store: Store, run: Run) -> dict:
    results = read_result(store, run, "results.json")
    if results is None:
        raise Problem(409, "not_finished", "This run has no results yet.")
    return results
