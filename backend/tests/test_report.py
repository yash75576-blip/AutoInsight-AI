"""Both saved examples are real engine output, so the report must cope with them as they are."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from autoinsight.report.report import build_report
from autoinsight.store.models import Dataset, Run
from autoinsight.summary import number, summarize

DOCS = Path(__file__).parents[2] / "docs"
RESULTS = json.loads((DOCS / "run-example.json").read_text("utf-8"))
TEST_SET = json.loads((DOCS / "test-set-example.json").read_text("utf-8"))


@pytest.fixture
def run():
    dataset = Dataset(filename="houses.csv", n_rows=300, n_columns=6)
    return Run(id=7, dataset=dataset, created_at=0.0, answers={"costly": False, "area": True})


def test_the_report_says_what_was_saved(run):
    page = build_report(run, RESULTS, TEST_SET)
    for text in (
        "Predicting price",
        "1 January 1970",
        "Random forest",
        "17.67 ± 0.03489",
        "236 were used to train",
        "costly was left out. It predicts price almost perfectly on its own",
        "Curved relationship (deal with this first)",
        "The spread alarm disappears once the shape problem is dealt with.",
        "No time order was declared.",
        "43.64",
        RESULTS["dataset_sha256"],
        RESULTS["diagnosis"]["note"],
    ):
        assert text in page, text


def test_names_from_the_file_are_shown_as_text(run):
    results = deepcopy(RESULTS)
    results["settings"]["target"] = results["inputs"][0] = "<script>alert(1)</script>"
    run.dataset.filename = "<img src=x>.csv"
    page = build_report(run, results, None)
    assert "<script" not in page
    assert "<img" not in page
    assert "&lt;script&gt;alert(1)" in page


def test_missing_numbers_do_not_break_the_report(run):
    results = deepcopy(RESULTS)
    results["leaderboard"][0]["spread"]["rmse"] = None
    results["leaderboard"][0]["average"]["r2"] = None
    results["diagnosis"]["findings"][0]["severity_value"] = None
    results["diagnosis"]["findings"][0]["remedies"][0] |= {"solved": None, "retest": []}
    page = build_report(run, results, None)
    assert "too large to measure" in page
    assert "This test cannot judge it" in page


def test_the_summary_counts_rounds_won_and_openings():
    said = summarize(RESULTS, {"openings": TEST_SET["openings"] * 2})
    board = RESULTS["leaderboard"]
    rounds = zip(board[0]["folds"], board[1]["folds"], strict=True)
    won = sum(ours["rmse"] < theirs["rmse"] for ours, theirs in rounds)
    assert f"in {won} of 3 rounds" in said[0]
    assert "The curve is clearest in area." in said[1]
    assert "opened 2 times" in said[2]


def test_the_summary_names_what_was_left_out_as_leakage():
    assert len(summarize(RESULTS, None, {"area": True})) == 2
    said = summarize(RESULTS, None, {"a": False, "b": False, "area": True, "c": False})
    assert said[1].startswith("a, b and c were left out. Each of them predicts price almost")


def test_the_summary_admits_when_nothing_beats_the_baseline():
    results = deepcopy(RESULTS)
    board = results["leaderboard"]
    board.sort(key=lambda row: row["model"] != "baseline")
    results["diagnosis"]["findings"] = []
    said = summarize(results, None)
    results |= {"diagnosis": None, "no_diagnosis": {"code": "x", "message": "Too few rows."}}
    assert summarize(results, None)[1].endswith(
        "not checked for statistical problems. Too few rows."
    )
    assert said[0].startswith("No model did better than the baseline")
    assert "found nothing that needs a fix" in said[1]


def test_numbers_are_easy_to_read():
    assert [number(v) for v in (None, 1234567.8, 17.6679, 0.0348)] == [
        "not available",
        "1,234,568",
        "17.67",
        "0.0348",
    ]
