import threading

import pytest
from app_helpers import houses, open_app, upload

from autoinsight.api import datasets
from autoinsight.engine.loading import load_csv
from autoinsight.engine.profiling import profile
from autoinsight.engine.types import TypeGuess, infer_types


@pytest.fixture
def app(tmp_path):
    with open_app(tmp_path) as client:
        yield client


@pytest.fixture
def dataset(app):
    return f"/api/datasets/{upload(app, houses()).json()['id']}"


def test_health_says_whether_the_worker_is_running(app):
    assert app.get("/api/health").json() == {"status": "ok", "worker": False}


def test_an_upload_can_be_listed_and_described(app, dataset):
    (listed,) = app.get("/api/datasets").json()
    assert (listed["filename"], listed["n_rows"], listed["n_columns"]) == ("houses.csv", 200, 7)
    described = app.get(dataset).json()
    assert described["dataset_id"] == listed["id"]
    types = {column["name"]: column["type"] for column in described["columns"]}
    assert types["house_id"] == "identifier"
    assert types["price"] == "number"
    assert {"likely_identifier", "possible_code"} <= {w["code"] for w in described["warnings"]}


def test_the_preview_shows_the_first_rows_as_written(app):
    made = upload(app, b"a,b\n007,\n=1+1,<b>x</b>\n" + b"1,2\n" * 100).json()
    preview = app.get(f"/api/datasets/{made['id']}/preview").json()
    assert preview["columns"] == ["a", "b"]
    assert preview["rows"][:2] == [["007", None], ["=1+1", "<b>x</b>"]]
    assert len(preview["rows"]) == 50


@pytest.mark.parametrize(
    ("content", "code"),
    [(b"", "empty_file"), (b"a,b\n", "no_rows"), (b"PK\x03\x04\x00\x00", "not_a_csv")],
)
def test_a_bad_file_is_explained(app, tmp_path, content, code):
    answer = upload(app, content)
    assert answer.status_code == 422
    assert answer.json()["code"] == code
    assert app.get("/api/datasets").json() == []
    assert list((tmp_path / "uploads").iterdir()) == []


def test_a_file_over_the_limit_is_refused(app, tmp_path, monkeypatch):
    monkeypatch.setattr(datasets, "MAX_BYTES", 1000)
    answer = upload(app, houses())
    assert (answer.status_code, answer.json()["code"]) == (422, "file_too_large")
    assert list((tmp_path / "uploads").iterdir()) == []


def test_a_file_name_cannot_choose_a_folder(app):
    made = upload(app, houses(), name="../../evil.csv").json()
    assert app.get(f"/api/datasets/{made['id']}").json()["filename"] == "evil.csv"


def test_other_websites_cannot_use_the_app(app):
    assert app.get("/api/datasets", headers={"host": "evil.example"}).status_code == 400
    for origin in ("https://evil.example", "null"):
        assert app.post("/api/runs/1/cancel", headers={"origin": origin}).status_code == 403
    # Our own pages, built or from Vite. The run does not exist, but the request gets through.
    for origin in ("http://127.0.0.1:8000", "http://localhost:5173"):
        assert app.post("/api/runs/1/cancel", headers={"origin": origin}).status_code == 404


def test_changing_one_type_gives_the_same_profile_as_starting_again(app, dataset, tmp_path):
    change = {"column": "zone", "type": "category"}
    changed = app.patch(f"{dataset}/columns", json=change).json()
    assert app.get(dataset).json() == changed
    assert changed.pop("example") is None

    path = tmp_path / "houses.csv"
    path.write_bytes(houses())
    table = load_csv(path, tmp_path / "again")
    types = infer_types(table.table) | {"zone": TypeGuess("category", "You chose this type")}
    expected = profile(table, changed["dataset_id"], types)
    for column in changed["columns"]:
        guessed = column.pop("guessed_type")
        assert guessed == ("number" if column["name"] == "zone" else column["type"])
    assert changed == expected


def test_going_back_to_our_guess_brings_back_its_reason(app, dataset):
    before = app.get(dataset).json()
    for column_type in ("category", "number"):
        after = app.patch(f"{dataset}/columns", json={"column": "zone", "type": column_type})
    assert after.json() == before


def test_changes_that_make_no_sense_are_refused(app, dataset):
    def status(change):
        return app.patch(f"{dataset}/columns", json=change).status_code

    assert status({"column": "nothing", "type": "number"}) == 404
    assert status({"column": "zone", "type": "colour"}) == 422
    assert app.get("/api/datasets/99").status_code == 404


def test_column_names_with_dots_and_slashes_work(app):
    made = upload(app, b"a.b,c/d\n" + b"".join(b"%d.5,x\n" % n**2 for n in range(30))).json()
    here = f"/api/datasets/{made['id']}"
    assert app.get(f"{here}/task", params={"target": "a.b"}).json()["task"] == "regression"
    change = {"column": "c/d", "type": "text"}
    assert app.patch(f"{here}/columns", json=change).status_code == 200


def test_the_task_follows_the_target(app, dataset):
    def suggest(target):
        return app.get(f"{dataset}/task", params={"target": target})

    assert suggest("price").json()["task"] == "regression"
    assert suggest("costly").json()["task"] == "classification"
    assert suggest("house_id").json()["code"] == "unsuitable_target"
    assert suggest("nothing").status_code == 404


def start(app, dataset) -> int:
    """No worker runs in these tests, so the run waits until it is cancelled."""
    return app.post(f"{dataset}/runs", json={"target": "price", "task": "regression"}).json()["id"]


def test_deleting_a_file_deletes_its_runs_and_folders(app, dataset, tmp_path):
    again = f"/api/datasets/{upload(app, houses()).json()['id']}"  # the same file, so one folder
    run = start(app, dataset)
    refused = app.delete(dataset)
    assert (refused.status_code, refused.json()["code"]) == (409, "busy")

    app.post(f"/api/runs/{run}/cancel")
    results = tmp_path / "runs" / str(run)
    results.mkdir(parents=True)
    (results / "results.json").write_text("{}")
    assert app.delete(dataset).status_code == 204
    assert not results.exists()
    for gone in (dataset, f"/api/runs/{run}"):
        assert app.get(gone).status_code == 404
        assert app.delete(gone).status_code == 404

    assert app.get(f"{again}/preview").status_code == 200
    assert app.delete(again).status_code == 204
    assert app.get("/api/datasets").json() == []
    assert list((tmp_path / "datasets").iterdir()) == []


def test_deleting_a_run_keeps_the_file_and_retires_the_number(app, dataset):
    run = start(app, dataset)
    assert app.delete(f"/api/runs/{run}").json()["code"] == "busy"
    app.post(f"/api/runs/{run}/cancel")
    assert app.delete(f"/api/runs/{run}").status_code == 204
    (listed,) = app.get("/api/datasets").json()
    assert listed["runs"] == []
    assert start(app, dataset) == run + 1


def test_files_that_cannot_be_deleted_are_named(app, dataset, tmp_path, monkeypatch):
    def in_use(folder):
        raise PermissionError

    monkeypatch.setattr(datasets.shutil, "rmtree", in_use)
    answer = app.delete(dataset)
    assert answer.json()["code"] == "files_left"
    (folder,) = (tmp_path / "datasets").iterdir()
    assert str(folder) in answer.json()["message"]
    assert app.get("/api/datasets").json() == []


def test_deleting_waits_for_an_upload_of_the_same_file(app, dataset, monkeypatch):
    deleting = threading.Thread(target=app.delete, args=(dataset,))

    def profile_while_deleting(*args):
        deleting.start()
        deleting.join(1)  # long enough to delete the folder, if nothing held it back
        return profile(*args)

    monkeypatch.setattr(datasets, "profile", profile_while_deleting)
    again = upload(app, houses()).json()["id"]
    deleting.join()
    assert app.get(dataset).status_code == 404
    assert app.get(f"/api/datasets/{again}/preview").status_code == 200
