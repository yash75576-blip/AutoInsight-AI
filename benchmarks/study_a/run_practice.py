"""Try every method on practice data. For development only, never a result.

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

from study_a import combined_tests, hetero_tests, separate_tests
from study_a.practice import DEVELOPMENT_ROWS, DEVELOPMENT_SHARE, make_practice, make_table
from study_a.scoring import calibrate, choose_cutoff, score
from study_a.separate_tests import Answer

RIVALS = {"separate_tests": separate_tests, "combined_tests": combined_tests}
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


def prepare(table: pd.DataFrame) -> tuple[Experiment, tuple, dict]:
    experiment = open_table(table)
    rows = development_rows(table, experiment)
    return experiment, rows, {name: m.find_evidence(*rows) for name, m in RIVALS.items()}


def main(calibration_tables: int = 100, repeats: int = 2) -> None:
    rng = np.random.default_rng(CALIBRATION_SEED)
    tables, labels = make_practice(repeats=repeats)
    sizes = {name: round(len(table) * DEVELOPMENT_SHARE) for name, table in tables.items()}
    answers: dict[str, dict[str, Answer]] = {name: {} for name in ["engine", *RIVALS]}
    hetero_answers: dict[str, Answer] = {}
    cases = {label["id"]: (label["true_causes"] or ["none"])[0] for label in labels}
    workers = max(1, (os.cpu_count() or 2) // 2)  # leave room for the rest of the laptop
    with ProcessPoolExecutor(workers) as pool:
        for size in DEVELOPMENT_ROWS:
            total = round(size / DEVELOPMENT_SHARE)
            clean = [make_table(rng, total, "none") for _ in range(calibration_tables)]
            ready = list(pool.map(prepare, clean, chunksize=10))
            experiments = [experiment for experiment, _, _ in ready]
            evidence = [found for _, _, found in ready]
            hetero = hetero_tests.find_evidence(
                {str(number): rows for number, (_, rows, _) in enumerate(ready)}
            )

            def engine_rate(cutoff, experiments=experiments):
                found = pool.map(partial(ask_engine, cutoff=cutoff), experiments, chunksize=10)
                return np.mean([bool(answer.findings) for answer in found])

            def rival_rate(cutoff, name, evidence=evidence):
                decide = RIVALS[name].decide
                return np.mean([bool(decide(found[name], cutoff).findings) for found in evidence])

            rates = {name: partial(rival_rate, name=name) for name in RIVALS}
            shared, cutoffs = calibrate({"engine": engine_rate, **rates})

            def hetero_rate(cutoff, hetero=hetero):
                return np.mean(
                    [bool(hetero_tests.decide(e, cutoff).findings) for e in hetero.values()]
                )

            # It tests less than the others, so it must not change the rate they share.
            hetero_cutoff = choose_cutoff(hetero_rate, shared)
            cutoffs_shown = cutoffs | {"hetero_tests": hetero_cutoff}
            print(f"{size} rows: shared rate {shared:.1%}, cut-offs {cutoffs_shown}")

            names = [name for name in tables if sizes[name] == size]
            ready = list(pool.map(prepare, [tables[name] for name in names], chunksize=10))
            ask = partial(ask_engine, cutoff=cutoffs["engine"])
            found = pool.map(ask, [experiment for experiment, _, _ in ready], chunksize=10)
            answers["engine"].update(zip(names, found, strict=True))
            for name, (_, _, results) in zip(names, ready, strict=True):
                for rival, method in RIVALS.items():
                    answers[rival][name] = method.decide(results[rival], cutoffs[rival])
            scored = {
                name: rows
                for name, (_, rows, _) in zip(names, ready, strict=True)
                if cases[name] in hetero_tests.CASES
            }
            for name, found_by_r in hetero_tests.find_evidence(scored).items():
                hetero_answers[name] = hetero_tests.decide(found_by_r, hetero_cutoff)
    print("\nPRACTICE DATA. Not a result, do not quote.")
    print("Method 2 only ever suggests squared_terms for a curve, so it cannot get the fix right")
    print("where only spline or interaction suits: here, s_shape and product.")
    for title, by_strength in [("MAIN TABLE", False), ("SECOND TABLE, by strength", True)]:
        for method, found in answers.items():
            table = score(found, labels, sizes, by_strength=by_strength)
            print(f"\n{title}: {method}\n{table.round(3).to_string(index=False)}")
    print(
        "\nheteroTests (separate table). It only looks for uneven noise, so it cannot name a curve."
    )
    scored_labels = [label for label in labels if label["id"] in hetero_answers]
    table = score(hetero_answers, scored_labels, sizes, score_fix=False)
    print(table.round(3).to_string(index=False))


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
