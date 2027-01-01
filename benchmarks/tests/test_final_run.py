import json

import numpy as np
import pandas as pd
import pytest

from study_a import every_method
from study_a.every_method import attempt, development_rows, development_size, find_rival_evidence
from study_a.final_run import read_folder, write_cutoffs, write_scores
from study_a.hetero_tests import find_rscript
from study_a.practice import make_table
from study_a.separate_tests import Evidence

needs_r = pytest.mark.skipif(find_rscript() is None, reason="R is not installed")


def save(folder, tables):
    """`tables` holds (ID, case, form, strength, fixes, table)."""
    folder.mkdir()
    labels = []
    for name, case, form, strength, fixes, table in tables:
        table.to_csv(folder / f"{name}.csv", index=False)
        causes = [] if case == "none" else [case]
        labels.append(
            {
                "id": name,
                "true_causes": causes,
                "acceptable_fixes": fixes,
                "form": form or None,
                "strength": strength or None,
            }
        )
    (folder / "labels.json").write_text(json.dumps(labels), encoding="utf-8")
    return folder


def clean(rng, name, rows=250):
    return (name, "none", "", 0, [], make_table(rng, rows, "none"))


@pytest.mark.parametrize("rows", [100, 126, 249, 250, 251, 1250])
def test_uses_the_same_rows_as_the_engine(rows):
    rng = np.random.default_rng(20)
    table = make_table(rng, rows, "none").sample(frac=1, random_state=1).reset_index(drop=True)
    development = every_method.open_table(table).split.development
    expected = table.iloc[development].sort_values("time")
    inputs, target = development_rows(table)
    assert list(target) == list(expected["y"])
    assert list(inputs["x1"]) == list(expected["x1"])
    assert development_size(table) == len(development)


def test_a_failure_is_recorded_for_every_method():
    broken = make_table(np.random.default_rng(21), 250, "none").assign(y=1.0)
    assert every_method.try_engine(broken.iloc[:5], 0.05).error
    found = find_rival_evidence(broken.iloc[:5])
    for name, method in every_method.RIVALS.items():
        answer = every_method.decide(method, found[name], 0.05)
        assert answer.error and answer.alarm and not answer.findings


def test_a_missing_p_value_is_a_failure_not_a_quiet_table():
    evidence = Evidence({"shape": float("nan"), "time": 0.9}, ())
    answer = every_method.decide(every_method.separate_tests, evidence, 0.05)
    assert "shape p-value is not a number" in answer.error


def test_setup_problems_stop_the_run():
    def no_memory():
        raise MemoryError

    with pytest.raises(MemoryError):
        attempt(no_memory)


@needs_r
def test_whole_run_with_a_failing_table(tmp_path):
    """Table f3 breaks every method: its inputs never change, so they cannot explain anything."""
    rng = np.random.default_rng(22)
    calibration = save(tmp_path / "calibration", [clean(rng, f"c{n}") for n in range(40)])
    cutoffs, results = tmp_path / "cutoffs.json", tmp_path / "results"
    write_cutoffs(calibration, cutoffs)
    saved = json.loads(cutoffs.read_text(encoding="utf-8"))["200"]
    assert saved["tables"] == 40
    assert set(saved["cutoffs"]) == {"engine", "separate_tests", "combined_tests", "hetero_tests"}
    assert max(saved["alarm_rates"].values()) <= saved["shared_rate"]

    product = make_table(rng, 250, "shape", "product", 1.5)
    broken = make_table(rng, 250, "none").assign(x1=1.0, x2=1.0, x3=1.0, x4=1.0)
    final = save(
        tmp_path / "final",
        [
            clean(rng, "f1"),
            ("f2", "shape", "product", 1.5, ["interaction"], product),
            ("f3", "spread", "gradual", 0.8, [], broken),
            ("f4", "time", "", 0.7, [], make_table(rng, 250, "time", "", 0.7)),
        ],
    )
    write_scores(final, cutoffs, results)
    answers = pd.read_csv(results / "answers.csv").set_index(["method", "id"])
    assert len(answers) == 3 * 4 + 3  # heteroTests is not asked about linked errors
    assert answers.loc[("combined_tests", "f2"), "fix"] == "interaction"
    for method in saved["cutoffs"]:
        assert isinstance(answers.loc[(method, "f3"), "error"], str), method
    main = pd.read_csv(results / "main.csv").set_index(["method", "case", "score"])["share"]
    assert main["engine", "spread", "failed"] == 1
    assert main["engine", "spread", "correct_cause"] == 0
    assert "failed on 1 of 3" in (results / "notes.txt").read_text(encoding="utf-8")

    with pytest.raises(FileExistsError):
        write_scores(final, cutoffs, results)
    with pytest.raises(FileExistsError):
        write_cutoffs(calibration, cutoffs)


def test_mistakes_in_a_folder_stop_it_first(tmp_path):
    rng = np.random.default_rng(23)
    tables = [clean(rng, "a"), clean(rng, "b")]
    good = save(tmp_path / "good", tables)
    read = read_folder(good)[0]
    assert set(read) == {"a", "b"}
    pd.testing.assert_frame_equal(read["a"], tables[0][-1], check_exact=True)
    (good / "b.csv").unlink()
    with pytest.raises(ValueError, match="one to one"):
        read_folder(good)

    name, *label, table = clean(rng, "a")
    table.loc[3, "x1"] = np.nan
    with pytest.raises(ValueError, match="must be a number"):
        read_folder(save(tmp_path / "missing", [(name, *label, table)]))

    curved = ("a", "shape", "hinge", 1, [], make_table(rng, 250, "shape", "hinge", 1.0))
    with pytest.raises(ValueError, match="clean tables"):
        write_cutoffs(save(tmp_path / "curved", [curved]), tmp_path / "cutoffs.json")


def test_final_tables_must_match_the_calibration_tables(tmp_path):
    folder = save(tmp_path / "final", [clean(np.random.default_rng(24), "a")])
    cutoffs = tmp_path / "cutoffs.json"
    cutoffs.write_text(json.dumps({"1000": {"columns": []}}), encoding="utf-8")
    with pytest.raises(ValueError, match="no cut-offs for tables with 200 rows"):
        write_scores(folder, cutoffs, tmp_path / "results")
    cutoffs.write_text(json.dumps({"200": {"columns": ["x1", "y"]}}), encoding="utf-8")
    with pytest.raises(ValueError, match="columns differ"):
        write_scores(folder, cutoffs, tmp_path / "results")
    assert not (tmp_path / "results").exists()
