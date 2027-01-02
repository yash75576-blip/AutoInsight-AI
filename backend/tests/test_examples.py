"""Each example promises a problem. These tests check that the app really finds it, and the fix."""

import pytest
from app_helpers import open_app

from autoinsight.engine.diagnostics import diagnose
from autoinsight.engine.runs import RunSettings, load_experiment
from autoinsight.engine.training import find_leakage_suspects
from autoinsight.examples.examples import EXAMPLES
from autoinsight.store.models import Run
from autoinsight.worker import DIAGNOSIS_ALPHA


@pytest.fixture
def experiment(tmp_path):
    """Press the button of an example, and return what the worker would start with."""

    def press(slug):
        with open_app(tmp_path) as app:
            number = app.post(f"/api/examples/{slug}").json()["id"]
            store = app.app.state.store
            with store.session() as db:
                run = db.get(Run, number)
                return load_experiment(store.parquet(run.dataset), RunSettings(**run.settings))

    return press


def _first_problem(experiment):
    assert find_leakage_suspects(experiment) == []
    diagnosis = diagnose(experiment, alpha=DIAGNOSIS_ALPHA)
    return next(f for f in diagnosis.findings if f.check == diagnosis.root_cause)


def test_fish_weight_follows_a_curve(experiment):
    curve = _first_problem(experiment("fish"))
    assert curve.check == "shape"
    assert (curve.remedies[0].name, curve.remedies[0].solved) == ("squared_terms", True)


def test_one_hotel_column_gives_the_answer_away(experiment):
    bookings = experiment("hotel")
    (suspect,) = find_leakage_suspects(bookings)
    assert suspect["column"] == "reservation_status"


def test_one_row_of_heights_was_typed_in_wrongly(experiment):
    wrong = _first_problem(experiment("heights"))
    assert wrong.check == "influence"
    assert [row + 2 for row in wrong.rows] == [13]  # line 13, because line 1 holds the names
    assert (wrong.remedies[0].name, wrong.remedies[0].solved) == ("inspect_rows", True)
    line = EXAMPLES["heights"].path.read_text("utf-8").splitlines()[12]
    assert line == "F,166,57,56,163"  # sex, weight and height, then what she said


@pytest.mark.parametrize("example", EXAMPLES.values(), ids=EXAMPLES)
def test_git_leaves_the_files_as_they_are(example):
    """On Windows, Git changes the ends of lines unless .gitattributes tells it not to."""
    assert b"\r" not in example.path.read_bytes()
