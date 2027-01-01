import json

import numpy as np
import pandas as pd
import pytest

from study_a.practice import CURVES, main, make_inputs, make_practice, make_table, missed_by_a_line
from study_a.separate_tests import largest_vif


def test_same_seed_gives_the_same_data():
    first, second = make_practice(repeats=1, clean=2), make_practice(repeats=1, clean=2)
    assert first[1] == second[1]
    for name in first[0]:
        pd.testing.assert_frame_equal(first[0][name], second[0][name])


def test_tables_give_no_clue_about_the_case():
    tables, labels = make_practice(repeats=1, clean=2)
    assert len({tuple(table.columns) for table in tables.values()}) == 1
    for table in tables.values():
        assert list(table["time"]) == list(range(1, len(table) + 1))
    assert set(labels[0]) == {"id", "true_causes", "acceptable_fixes", "form", "strength"}


def test_no_table_has_strongly_overlapping_columns():
    tables, _ = make_practice(repeats=1, clean=5)
    assert max(largest_vif(table.drop(columns=["time", "y"])) for table in tables.values()) < 5


@pytest.mark.parametrize("form", CURVES)
def test_fix_labels_are_fair(form):
    """A fix may be labelled right only if it can follow most of the curve."""
    x = make_inputs(np.random.default_rng(1), 50_000)
    curve = missed_by_a_line(x, CURVES[form][0](x))
    first = x[:, 0]
    knots = np.quantile(first, [0.1, 0.3, 0.5, 0.7, 0.9])
    terms = {
        "squared_terms": x**2,
        "spline": np.column_stack(
            [np.maximum(first - knot, 0) ** 3 for knot in knots] + [first**2]
        ),
        "interaction": (x[:, 0] * x[:, 1])[:, None],
    }
    for fix, extra in terms.items():
        design = np.column_stack([np.ones(len(x)), x, extra])
        rest = curve - design @ np.linalg.lstsq(design, curve, rcond=None)[0]
        explained = 1 - rest.var()
        assert (explained > 0.5) == (fix in CURVES[form][1]), (fix, explained)


def test_planted_problems_are_really_there():
    rng = np.random.default_rng(2)

    def errors(case, form, strength):
        table = make_table(rng, 20_000, case, form, strength)
        x = np.column_stack([np.ones(20_000), table.filter(like="x")])
        return table, table["y"] - x @ np.linalg.lstsq(x, table["y"], rcond=None)[0]

    _, linked = errors("time", "", 0.7)
    assert linked.autocorr(1) == pytest.approx(0.7, abs=0.03)
    table, uneven = errors("spread", "two_groups", 0.8)
    assert uneven[table.x2 > 0].std() / uneven[table.x2 <= 0].std() == pytest.approx(2.6, abs=0.1)
    _, clean = errors("none", "", 0)
    assert abs(clean.autocorr(1)) < 0.03


def test_files_are_written_once(tmp_path):
    main(str(tmp_path / "data"))
    labels = json.loads((tmp_path / "data" / "labels.json").read_text(encoding="utf-8"))
    assert len(list((tmp_path / "data").glob("*.csv"))) == len(labels)
    with pytest.raises(FileExistsError):
        main(str(tmp_path / "data"))
