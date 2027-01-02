"""The whole path through the real routes, with a real worker in another process."""

import json
from pathlib import Path

import pytest
from app_helpers import houses, open_app, upload, when_idle

from autoinsight import worker
from autoinsight.processes import start_process
from autoinsight.store.models import Run

REGRESSION = {"target": "price", "task": "regression", "n_folds": 3}
CUTOFFS = Path(__file__).parents[2] / "docs" / "study-a-cutoffs.json"


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    root = tmp_path_factory.mktemp("var")
    with open_app(root) as client:
        helper = start_process(worker.main, root)
        yield client
        helper.terminate()
        helper.join()


@pytest.fixture(scope="module")
def dataset(app):
    return f"/api/datasets/{upload(app, houses()).json()['id']}"


@pytest.fixture(scope="module")
def finished(app, dataset):
    """A run where the user said they would not know the suspect, so it is left out."""
    run = app.post(f"{dataset}/runs", json={**REGRESSION, "leave_out": ["costly"]}).json()
    asked = when_idle(app, run["id"])
    assert asked["state"] == "questions"
    assert [suspect["column"] for suspect in asked["suspects"]] == ["tax"]
    app.post(f"/api/runs/{run['id']}/answers", json={"known": {"tax": False}})
    done = when_idle(app, run["id"])
    assert done["state"] == "finished", done["job"]["error"]
    return run["id"]


def test_what_the_user_would_not_know_is_left_out(app, finished):
    answer = app.get(f"/api/runs/{finished}/results").json()
    results = answer["results"]
    assert results["inputs"] == ["area", "city", "zone"]
    assert results["settings"]["leave_out"] == ["costly", "tax"]
    assert app.get(f"/api/runs/{finished}").json()["choices"]["leave_out"] == ["costly", "tax"]
    assert answer["summary"][1].startswith("tax was left out.")
    assert results["leakage_suspects"] == []
    assert results["diagnosis"]["root_cause"] == "shape"
    assert {row["model"] for row in results["leaderboard"]} <= set(answer["names"]["models"])
    assert {c["check"] for c in results["diagnosis"]["checks"]} == set(answer["names"]["checks"])


def test_the_test_set_opens_once_unless_the_user_insists(app, finished):
    here = f"/api/runs/{finished}"
    assert app.get(f"{here}/results").json()["test_set"] is None
    assert app.post(f"{here}/test-set", json={"model": "magic"}).status_code == 404

    app.post(f"{here}/test-set", json={"model": "linear"})
    assert when_idle(app, finished)["job"]["status"] == "done"
    refused = app.post(f"{here}/test-set", json={"model": "lightgbm"})
    assert (refused.status_code, refused.json()["code"]) == (409, "test_set_already_opened")
    assert len(app.get(f"{here}/results").json()["test_set"]["openings"]) == 1

    app.post(f"{here}/test-set", json={"model": "lightgbm", "again": True})
    assert when_idle(app, finished)["state"] == "finished"
    after = app.get(f"{here}/results").json()
    assert [opening["model"] for opening in after["test_set"]["openings"]] == [
        "linear",
        "lightgbm",
    ]
    assert "opened 2 times" in after["summary"][-1]


def test_the_report_opens_without_the_app(app, finished):
    report = app.get(f"/api/runs/{finished}/report")
    assert report.headers["content-type"].startswith("text/html")
    assert "Curved relationship" in report.text
    for outside in ("<script", "src=", "href=", "url("):
        assert outside not in report.text
    saved = app.get(f"/api/runs/{finished}/report", params={"download": True})
    assert "attachment" in saved.headers["content-disposition"]
    assert saved.text == report.text


def test_a_run_without_suspects_trains_at_once(app, dataset):
    wanted = {"target": "costly", "task": "classification", "n_folds": 3}
    leave_out = ["price", "tax", "area"]
    run = app.post(f"{dataset}/runs", json={**wanted, "leave_out": leave_out}).json()
    done = when_idle(app, run["id"])
    while done["job"]["kind"] == "check":
        done = when_idle(app, run["id"])
    assert done["state"] == "finished", done["job"]["error"]
    answer = app.get(f"/api/runs/{run['id']}/results").json()
    assert answer["results"]["no_diagnosis"]["code"] == "not_regression"
    report = app.get(f"/api/runs/{run['id']}/report").text
    assert answer["results"]["no_diagnosis"]["message"] in report


def test_an_example_runs_without_a_file(app):
    offered = app.get("/api/examples").json()
    assert [example["slug"] for example in offered] == ["fish", "hotel", "heights"]
    assert app.post("/api/examples/nothing").status_code == 404

    run = app.post("/api/examples/fish").json()
    assert run["example"] == offered[0]
    assert run["choices"]["split"] == "random" and run["choices"]["split_column"] is None
    done = when_idle(app, run["id"])
    assert done["state"] == "finished", done["job"]["error"]
    results = app.get(f"/api/runs/{run['id']}/results").json()["results"]
    assert results["inputs"] == ["Species", "Length1", "Length2", "Length3", "Height", "Width"]
    assert results["diagnosis"]["root_cause"] == "shape"
    # If each check were allowed its own 5%, uneven noise would be a problem of its own here.
    assert [symptom["check"] for symptom in results["diagnosis"]["symptoms"]] == ["spread"]
    assert app.get(f"/api/datasets/{run['dataset_id']}").json()["example"] == offered[0]


def test_the_app_is_as_strict_as_study_a():
    """The README says that the published results describe the app, so they must match."""
    sizes = json.loads(CUTOFFS.read_text("utf-8")).values()
    assert worker.DIAGNOSIS_ALPHA == min(size["cutoffs"]["engine"] for size in sizes)


def test_every_question_needs_an_answer(app, dataset):
    run = app.post(f"{dataset}/runs", json=REGRESSION).json()
    here = f"/api/runs/{run['id']}"
    when_idle(app, run["id"])
    assert app.post(f"{here}/answers", json={"known": {}}).status_code == 422
    assert app.get(f"{here}/results").json()["code"] == "not_finished"
    assert app.post(f"{here}/test-set", json={"model": "linear"}).status_code == 409


def test_a_problem_with_the_data_is_shown(app):
    small = upload(app, b"a,b\n" + b"".join(b"%d.5,%d.25\n" % (n, n * n) for n in range(6))).json()
    wanted = {"target": "b", "task": "regression"}
    run = app.post(f"/api/datasets/{small['id']}/runs", json=wanted).json()
    stopped = when_idle(app, run["id"])
    assert stopped["state"] == "stopped"
    assert stopped["job"]["error"]["code"] == "too_few_rows"


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"target": "nothing"}, "unknown_column"),
        ({"leave_out": ["nothing"]}, "unknown_column"),
        ({"target": "city"}, "target_is_not_a_number"),
        ({"split": "group"}, "no_split_column"),
        ({"split": "time", "split_column": "price"}, "split_by_target"),
    ],
)
def test_choices_that_cannot_work_are_refused(app, dataset, change, code):
    answer = app.post(f"{dataset}/runs", json=REGRESSION | change)
    assert (answer.status_code, answer.json()["code"]) == (422, code)


@pytest.mark.parametrize(("split", "column"), [("group", "area"), ("time", "zone")])
def test_groups_and_times_reach_the_engine(app, dataset, split, column):
    wanted = {**REGRESSION, "leave_out": ["tax", "costly"], "split": split, "split_column": column}
    run = app.post(f"{dataset}/runs", json=wanted).json()
    assert run["choices"] == wanted  # so the setup page can offer them again
    app.post(f"/api/runs/{run['id']}/cancel")
    with app.app.state.store.session() as db:
        settings = db.get(Run, run["id"]).settings
    assert settings[f"{split}_column"] == column
