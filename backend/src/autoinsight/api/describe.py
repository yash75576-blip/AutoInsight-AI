"""Describe a run to the screens, in words they can show as they are."""

import json
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from autoinsight import names
from autoinsight.engine.training import default_models
from autoinsight.examples.examples import recognise
from autoinsight.store.models import Job, Run
from autoinsight.store.store import Store

ACTIVE = ("queued", "running")


def describe_run(store: Store, db: Session, run: Run) -> dict:
    """What the screens need to follow a run. The results are separate, because they are long."""
    job = run.jobs[-1]
    waiting = select(func.count()).where(Job.status.in_(ACTIVE), Job.id < job.id)
    return {
        "id": run.id,
        "dataset_id": run.dataset_id,
        "filename": run.dataset.filename,
        "target": run.settings["target"],
        "task": run.settings["task"],
        "state": run_state(store, run),
        "suspects": run.suspects,
        "choices": _choices(run.settings),
        "example": recognise(run.dataset.sha256),
        "created_at": run.created_at,
        "worker": store.worker_is_alive(db),
        "job": {
            "id": job.id,
            "kind": job.kind,
            "status": job.status,
            "model": job.model,
            "stage": _stage(job, run.settings["task"]),
            "step": _step(job, run.settings),
            "done": job.done,
            "total": job.total,
            "ahead": db.scalar(waiting) if job.status == "queued" else 0,
            "waited": round(time.time() - job.created_at) if job.status == "queued" else 0,
            "cancelling": job.cancel_requested and job.status == "running",
            "seconds": round((job.finished_at or time.time()) - job.started_at)
            if job.started_at
            else None,
            "error": {"code": job.error_code, "message": job.error_message}
            if job.error_code
            else None,
        },
    }


def run_state(store: Store, run: Run) -> str:
    """working, questions, finished or stopped."""
    if (store.run_folder(run) / "results.json").exists():
        return "finished"
    job = run.jobs[-1]
    if job.status in ACTIVE:
        return "working"
    return "questions" if job.kind == "check" and job.status == "done" else "stopped"


def _choices(settings: dict) -> dict:
    """What the user chose, in the shape of NewRun, so that the setup page can start from it."""
    group, time_order = settings["group_column"], settings["time_column"]
    return {
        "target": settings["target"],
        "task": settings["task"],
        "split": "group" if group else "time" if time_order else "random",
        "split_column": group or time_order,
        "leave_out": settings["leave_out"],
        "n_folds": settings["n_folds"],
    }


def _stage(job: Job, task: str) -> str:
    if job.kind == "check" or job.total == 0:
        return "checking"
    if job.done < job.total:
        return "training"
    return "diagnosing" if task == "regression" else "saving"


def _step(job: Job, settings: dict) -> str:
    """Say what is running now. The engine is silent before its first model and after its last."""
    if job.status == "queued":
        return "Waiting to start"
    if job.kind == "open_test":
        return f"Training {names.MODELS[job.model]} on all development rows, then scoring it"
    stage = _stage(job, settings["task"])
    if stage == "checking":
        return "Checking for leakage"
    if stage == "training":
        model = list(default_models(settings["task"]))[job.done // settings["n_folds"]]
        fold = job.done % settings["n_folds"] + 1
        return f"Training {names.MODELS[model]}, round {fold} of {settings['n_folds']}"
    return "Running diagnosis" if stage == "diagnosing" else "Saving the results"


def read_result(store: Store, run: Run, name: str) -> dict | None:
    """One of the files in the run's folder, or None if it is not there yet."""
    path = store.run_folder(run) / name
    return json.loads(path.read_text("utf-8")) if path.exists() else None
