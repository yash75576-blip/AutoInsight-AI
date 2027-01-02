"""Stop the work at bad moments. Nothing may keep running, and nothing may be lost."""

import time

import psutil
import pytest
from app_helpers import open_app, slow_table, upload, wait_until, when_idle

from autoinsight import worker
from autoinsight.processes import start_process


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    root = tmp_path_factory.mktemp("var")
    with open_app(root) as client:
        client.root = root
        client.dataset = upload(client, slow_table()).json()["id"]
        yield client


@pytest.fixture
def start_worker(app):
    started = []

    def start():
        started.append(start_process(worker.main, app.root))
        return started[-1]

    yield start
    for process in started:
        process.kill()
        process.join()


def start_run(app) -> int:
    wanted = {"target": "y", "task": "regression"}
    return app.post(f"/api/datasets/{app.dataset}/runs", json=wanted).json()["id"]


def forest_is_training(app, run_id: int):
    """The first forest starts after five baselines and five straight lines."""

    def check():
        run = app.get(f"/api/runs/{run_id}").json()
        assert run["state"] == "working", run
        return run["job"]["done"] >= 10

    return wait_until(check)


def processes_of(helper) -> list[psutil.Process]:
    """Everything the worker started, except the tidying process that Python adds on Linux."""
    found = psutil.Process(helper.pid).children(recursive=True)
    found = [process for process in found if "resource_tracker" not in " ".join(process.cmdline())]
    assert found
    return found


def all_gone(processes: list[psutil.Process]) -> bool:
    return not any(process.is_running() for process in processes)


def test_cancelling_stops_a_model_within_5_seconds(app, start_worker):
    helper = start_worker()
    run = start_run(app)
    forest_is_training(app, run)
    working = processes_of(helper)

    start = time.monotonic()
    app.post(f"/api/runs/{run}/cancel")
    stopped = when_idle(app, run)
    assert time.monotonic() - start < 5
    assert (stopped["state"], stopped["job"]["status"]) == ("stopped", "cancelled")
    assert all_gone(working)


def test_closing_the_worker_leaves_nothing_running(app, start_worker):
    helper = start_worker()
    run = start_run(app)
    forest_is_training(app, run)
    working = processes_of(helper)
    helper.kill()  # no chance to tidy up, like a crash
    wait_until(lambda: all_gone(working), 5)
    assert app.get(f"/api/runs/{run}").json()["job"]["status"] == "running"

    start_worker()
    interrupted = when_idle(app, run)
    assert interrupted["job"]["error"]["code"] == "interrupted"
    app.post(f"/api/runs/{run}/retry")
    forest_is_training(app, run)
    app.post(f"/api/runs/{run}/cancel")
    when_idle(app, run)


def test_a_waiting_job_can_be_cancelled_without_a_worker(app):
    run = start_run(app)
    assert app.get(f"/api/runs/{run}").json()["job"]["step"] == "Waiting to start"
    assert app.post(f"/api/runs/{run}/cancel").json()["job"]["status"] == "cancelled"


def test_a_second_worker_steps_aside(start_worker):
    both = [start_worker(), start_worker()]
    wait_until(lambda: sum(process.is_alive() for process in both) == 1)
    time.sleep(1)
    assert sum(process.is_alive() for process in both) == 1
