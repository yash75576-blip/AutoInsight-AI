"""The second program. It takes jobs from the database and does them one at a time.

Each job runs in a child process, because a model that is being trained cannot be interrupted.
To cancel, the worker ends the child. The child only reads and writes files, and tells the worker
how it is doing through a pipe, so ending it at any moment cannot damage the database.

    uv run python -m autoinsight.worker
"""

import multiprocessing
import os
import subprocess
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path

from filelock import FileLock, Timeout
from sqlalchemy import select, update

from autoinsight.engine.errors import DatasetError
from autoinsight.engine.runs import RunSettings, load_experiment, open_saved_test_set, run
from autoinsight.engine.training import find_leakage_suspects
from autoinsight.store.models import Job, Run, Worker
from autoinsight.store.store import Store, default_root

LOOK_EVERY = 0.5  # seconds between looking for a job, or for a request to cancel

CLOSED = "The app was closed before this finished. Nothing is lost, so you can start it again."
NO_ANSWER = "The work stopped without an answer. The computer may have run out of memory."
OUR_FAULT = (
    "Something went wrong in our code, not in your file. The details are in the window where the "
    "app was started."
)


@dataclass(frozen=True)
class Work:
    """What a child process needs to know. On Windows it starts empty, so it gets only values."""

    kind: str
    parquet: Path
    settings: dict
    folder: Path
    model: str | None
    again: bool


@dataclass
class Outcome:
    status: str  # done, failed or cancelled
    suspects: list = field(default_factory=list)
    code: str | None = None
    message: str | None = None


def main(root: Path | str | None = None) -> int:
    store = Store(root or default_root())
    store.prepare()
    lock = FileLock(store.root / "worker.lock")
    try:
        # The operating system holds this lock, and frees it even if the worker crashes.
        lock.acquire(timeout=0)
    except Timeout:
        print("Another worker is already running, so this one is not needed.")
        return 1
    print("The worker is ready.")
    try:
        _close_interrupted_jobs(store)
        while True:
            _show_alive(store)
            job = _take_next_job(store)
            if job:
                _do(store, job)
            else:
                time.sleep(LOOK_EVERY)
    except KeyboardInterrupt:
        return 0
    finally:
        lock.release()
        store.close()


def beside_the_app() -> None:
    """How `python -m autoinsight` runs the worker, so that closing the app closes both."""
    stop_with_parent()
    main()


def start_process(target, *args) -> multiprocessing.Process:
    """Start a Python process the same way on every system: from nothing."""
    process = multiprocessing.get_context("spawn").Process(target=target, args=args)
    process.start()
    return process


def stop_with_parent() -> None:
    """Call this first in a child process. If the parent dies, even by force, so does the child."""

    def wait() -> None:
        multiprocessing.parent_process().join()
        os._exit(1)

    threading.Thread(target=wait, daemon=True).start()


def _close_interrupted_jobs(store: Store) -> None:
    """Only one worker can hold the lock, so a job still marked as running has lost its worker."""
    with store.session() as db, db.begin():
        for job in db.scalars(select(Job).where(Job.status == "running")):
            _finish(store, job, Outcome("failed", code="interrupted", message=CLOSED))


def _show_alive(store: Store) -> None:
    with store.session() as db, db.begin():
        db.merge(Worker(id=1, seen_at=time.time()))


def _take_next_job(store: Store) -> Job | None:
    with store.session() as db, db.begin():
        job = db.scalar(select(Job).where(Job.status == "queued").order_by(Job.id).limit(1))
        if job is None:
            return None
        # The user may cancel at this very moment, so only take it if it is still waiting.
        taken = db.execute(
            update(Job)
            .where(Job.id == job.id, Job.status == "queued")
            .values(status="running", started_at=time.time())
        )
        return job if taken.rowcount else None


def _do(store: Store, job: Job) -> None:
    with store.session() as db, db.begin():
        record = db.get(Run, job.run_id)
        if job.kind == "train":
            record.code_version = code_version()
        work = Work(
            kind=job.kind,
            parquet=store.parquet(record.dataset),
            settings=record.settings,
            folder=store.run_folder(record),
            model=job.model,
            again=job.again,
        )
    outcome = _watch(store, job.id, work)
    with store.session() as db, db.begin():
        _finish(store, db.get(Job, job.id), outcome)


def _watch(store: Store, job_id: int, work: Work) -> Outcome:
    """Run the work in a child process until it answers, stops, or the user cancels."""
    ours, theirs = multiprocessing.get_context("spawn").Pipe(duplex=False)
    child = start_process(_child, work, theirs)
    theirs.close()  # so that the pipe ends when the child does
    last_sign = 0.0
    try:
        while True:
            try:
                if ours.poll(LOOK_EVERY):
                    kind, *details = ours.recv()
                    if kind != "progress":
                        child.join(10)
                        return Outcome(kind, *details)
                    _save_progress(store, job_id, *details)
            except EOFError:
                return Outcome("failed", code="stopped", message=NO_ANSWER)
            if time.time() - last_sign > 1:
                last_sign = time.time()
                _show_alive(store)
                if _cancel_requested(store, job_id):
                    return Outcome("cancelled")
    finally:
        child.kill()
        child.join()
        ours.close()


def _save_progress(store: Store, job_id: int, done: int, total: int) -> None:
    with store.session() as db, db.begin():
        db.execute(update(Job).where(Job.id == job_id).values(done=done, total=total))


def _cancel_requested(store: Store, job_id: int) -> bool:
    with store.session() as db:
        return bool(db.scalar(select(Job.cancel_requested).where(Job.id == job_id)))


def _finish(store: Store, job: Job, outcome: Outcome) -> None:
    if job.kind == "train" and (store.run_folder(job.run) / "results.json").exists():
        # It is written last, so the run is complete even if it was stopped a moment later.
        outcome = Outcome("done")
    job.status = outcome.status
    job.error_code, job.error_message = outcome.code, outcome.message
    job.finished_at = time.time()
    if job.kind == "check" and outcome.status == "done":
        job.run.suspects = outcome.suspects
        if not outcome.suspects:  # there is nothing to ask the user, so carry on
            job.run.jobs.append(Job(kind="train"))


def _child(work: Work, pipe) -> None:
    """Runs in the child process. Its last message says how the work ended."""
    stop_with_parent()
    try:
        settings = RunSettings(**work.settings)
        if work.kind == "check":
            pipe.send(("done", find_leakage_suspects(load_experiment(work.parquet, settings))))
            return
        if work.kind == "train":
            run(
                work.parquet,
                settings,
                work.folder,
                on_progress=lambda done, total: pipe.send(("progress", done, total)),
            )
        else:
            open_saved_test_set(work.folder, work.parquet, work.model, again=work.again)
        pipe.send(("done",))
    except DatasetError as error:
        pipe.send(("failed", [], error.code, error.message))
    except KeyboardInterrupt:
        pass
    except Exception:
        traceback.print_exc()
        pipe.send(("failed", [], "unexpected", OUR_FAULT))


def code_version() -> str | None:
    """The Git commit, ending in -dirty if the code was edited. None if Git cannot say."""
    try:
        answer = subprocess.run(
            ["git", "describe", "--always", "--dirty", "--abbrev=40", "--exclude=*"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return answer.stdout.strip() or None


if __name__ == "__main__":
    raise SystemExit(main())
