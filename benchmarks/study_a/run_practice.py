"""Try the engine and method 2 on practice data. For development only, never a result.

python -m study_a.run_practice            about 5 minutes on a laptop
python -m study_a.run_practice 1000 20    more clean tables and repeats, much slower
"""

import os
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial

import numpy as np
import pandas as pd
from autoinsight.engine.diagnostics import diagnose
from autoinsight.engine.training import Experiment, create_experiment
from autoinsight.engine.types import infer_types

from study_a import separate_tests
from study_a.practice import DEVELOPMENT_ROWS, DEVELOPMENT_SHARE, make_practice, make_table
from study_a.scoring import calibrate, score
from study_a.separate_tests import Answer, Evidence

CALIBRATION_SEED = 2028  # practice only, like every seed in this folder


def open_table(table: pd.DataFrame) -> Experiment:
    """Hand a table to the engine as text, the way it arrives from a CSV file."""
    text = table.astype("string")
    return create_experiment(
        text, infer_types(text), "y", "regression", time_column="time", leave_out={"time"}
    )


def development_rows(
    table: pd.DataFrame, experiment: Experiment
) -> tuple[pd.DataFrame, np.ndarray]:
    """The same rows the engine sees, in time order, without the time column."""
    rows = table.iloc[experiment.split.development].sort_values("time", kind="stable")
    return rows.drop(columns=["time", "y"]), rows["y"].to_numpy()


def ask_engine(experiment: Experiment, cutoff: float) -> Answer:
    result = diagnose(experiment, alpha=cutoff)
    first_fix = {finding.check: finding.remedies[0].name for finding in result.findings}
    return Answer(
        result.root_cause,
        first_fix.get(result.root_cause),
        tuple(finding.check for finding in result.findings),
    )


def prepare(table: pd.DataFrame) -> tuple[Experiment, Evidence]:
    experiment = open_table(table)
    return experiment, separate_tests.find_evidence(*development_rows(table, experiment))


def main(calibration_tables: int = 100, repeats: int = 2) -> None:
    rng = np.random.default_rng(CALIBRATION_SEED)
    tables, labels = make_practice(repeats=repeats)
    sizes = {name: round(len(table) * DEVELOPMENT_SHARE) for name, table in tables.items()}
    answers: dict[str, dict[str, Answer]] = {"engine": {}, "separate_tests": {}}
    workers = max(1, (os.cpu_count() or 2) // 2)  # leave room for the rest of the laptop
    with ProcessPoolExecutor(workers) as pool:
        for size in DEVELOPMENT_ROWS:
            total = round(size / DEVELOPMENT_SHARE)
            clean = [make_table(rng, total, "none") for _ in range(calibration_tables)]
            ready = list(pool.map(prepare, clean, chunksize=10))
            experiments = [experiment for experiment, _ in ready]
            evidence = [found for _, found in ready]

            def engine_rate(cutoff, experiments=experiments):
                found = pool.map(partial(ask_engine, cutoff=cutoff), experiments, chunksize=10)
                return np.mean([bool(answer.findings) for answer in found])

            def separate_rate(cutoff, evidence=evidence):
                return np.mean([bool(separate_tests.decide(e, cutoff).findings) for e in evidence])

            shared, cutoffs = calibrate({"engine": engine_rate, "separate_tests": separate_rate})
            print(f"{size} rows: shared rate {shared:.1%}, cut-offs {cutoffs}")

            names = [name for name in tables if sizes[name] == size]
            ready = list(pool.map(prepare, [tables[name] for name in names], chunksize=10))
            ask = partial(ask_engine, cutoff=cutoffs["engine"])
            found = pool.map(ask, [experiment for experiment, _ in ready], chunksize=10)
            answers["engine"].update(zip(names, found, strict=True))
            for name, (_, evidence_for_table) in zip(names, ready, strict=True):
                answers["separate_tests"][name] = separate_tests.decide(
                    evidence_for_table, cutoffs["separate_tests"]
                )
    print("\nPRACTICE DATA. Not a result, do not quote.")
    for method, found in answers.items():
        print(f"\n{method}\n{score(found, labels, sizes).round(3).to_string(index=False)}")


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
