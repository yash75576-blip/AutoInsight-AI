import numpy as np
import pytest
from statsmodels.api import OLS, add_constant
from statsmodels.stats.diagnostic import het_white

from study_a import separate_tests
from study_a.hetero_tests import Evidence, decide, find_evidence, find_rscript
from study_a.practice import make_table

needs_r = pytest.mark.skipif(find_rscript() is None, reason="R is not installed")


def split(table):
    return table.drop(columns=["time", "y"]), table["y"].to_numpy()


@needs_r
def test_matches_the_same_tests_in_python():
    """Checks the right table gets the right p-values, and that R runs the tests the spec names."""
    rng = np.random.default_rng(12)
    tables = {
        "p-0002": split(make_table(rng, 200, "none")),
        "p-0001": split(make_table(rng, 200, "spread", "gradual", 0.8)),
        "0003": split(make_table(rng, 150, "shape", "product", 1.0)),
    }
    found = find_evidence(tables)
    for name, (inputs, target) in tables.items():
        exog = add_constant(inputs.to_numpy())
        white = het_white(OLS(target, exog).fit().resid, exog)[1]
        assert found[name].white == pytest.approx(white, rel=1e-6)
        koenker = separate_tests.find_evidence(inputs, target).p_values["spread"]
        assert found[name].koenker == pytest.approx(koenker, rel=1e-6)


@needs_r
def test_one_failure_does_not_stop_the_rest():
    """White's test refuses fewer than 20 rows, and heteroTests would then use a different one."""
    rng = np.random.default_rng(13)
    tables = {
        "small": split(make_table(rng, 18, "none")),
        "fine": split(make_table(rng, 50, "none")),
    }
    found = find_evidence(tables)
    assert "another test was used instead of white" in found["small"].error
    assert isinstance(found["fine"], Evidence)


def test_either_test_is_enough():
    assert decide(Evidence(white=0.01, koenker=0.5), 0.05).findings == ("spread",)
    assert decide(Evidence(white=0.5, koenker=0.01), 0.05).cause == "spread"
    assert decide(Evidence(white=0.05, koenker=0.5), 0.05).findings == ()
