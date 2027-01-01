"""Run every method on a set of tables. The practice run and the final run both use this.

If a method fails on a table, the run goes on and the failure is scored against that method. Setup
problems, such as R missing, stop the run instead.
"""

import os
from collections.abc import Callable, Mapping
from concurrent.futures import ProcessPoolExecutor
from functools import partial

import numpy as np
import pandas as pd
from autoinsight.engine.diagnostics import diagnose
from autoinsight.engine.training import Experiment, create_experiment
from autoinsight.engine.types import infer_types

from study_a import combined_tests, hetero_tests, separate_tests
from study_a.practice import DEVELOPMENT_SHARE
from study_a.scoring import SHARED_RATE, calibrate, score
from study_a.separate_tests import Answer, valid

RIVALS = {"separate_tests": separate_tests, "combined_tests": combined_tests}
METHODS = ("engine", *RIVALS)
NOTES = (
    "Method 2 (separate_tests) only ever suggests squared_terms for a curve. It cannot get the fix "
    "right where only spline or interaction suits, as with S-shaped curves and products.\n"
    "heteroTests only looks for uneven noise, so it cannot name a curve. It has its own table.\n"
    "A failure counts as a wrong cause and fix, or as a false alarm on a clean table."
)

Tables = Mapping[str, pd.DataFrame]


def start_workers() -> ProcessPoolExecutor:
    return ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2))  # leave room for other programs


def development_size(table: pd.DataFrame) -> int:
    return int(DEVELOPMENT_SHARE * len(table))


def development_rows(table: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """The same rows the engine uses, in time order. Found without it, in case it fails."""
    rows = table.sort_values("time", kind="stable").iloc[: development_size(table)]
    return rows.drop(columns=["time", "y"]), rows["y"].to_numpy()


def open_table(table: pd.DataFrame) -> Experiment:
    """Hand a table to the engine as text, the way it arrives from a CSV file."""
    text = table.astype("string")
    return create_experiment(
        text, infer_types(text), "y", "regression", time_column="time", leave_out={"time"}
    )


def attempt(step: Callable, *args):
    """The result of a step, or a failed answer that says what went wrong."""
    try:
        return step(*args)
    except (ImportError, MemoryError):  # the computer's fault, not the method's
        raise
    except Exception as error:
        return Answer.failed(f"{type(error).__name__}: {error}")


def ask_engine(table: pd.DataFrame, cutoff: float) -> Answer:
    result = diagnose(open_table(table), alpha=cutoff)
    for check in result.checks:
        for test in check["tests"]:
            if test["p_value"] is not None:
                valid(test["p_value"], check["check"])
    first_fix = {
        finding.check: finding.remedies[0].name if finding.remedies else None
        for finding in result.findings
    }
    return Answer(
        result.root_cause,
        first_fix.get(result.root_cause),
        tuple(finding.check for finding in result.findings),
    )


def try_engine(table: pd.DataFrame, cutoff: float) -> Answer:
    return attempt(ask_engine, table, cutoff)


def find_rival_evidence(table: pd.DataFrame) -> dict:
    rows = development_rows(table)
    return {name: attempt(method.find_evidence, *rows) for name, method in RIVALS.items()}


def decide(method, evidence, cutoff: float) -> Answer:
    if isinstance(evidence, Answer):  # it already failed
        return evidence
    return attempt(method.decide, evidence, cutoff)


def set_cutoffs(pool: ProcessPoolExecutor, tables: Tables) -> dict:
    """The cut-offs for clean tables of one size, with what anyone would need to check them."""
    sheets = list(tables.values())
    evidence = list(pool.map(find_rival_evidence, sheets, chunksize=10))
    hetero = hetero_tests.find_evidence({name: development_rows(t) for name, t in tables.items()})

    def engine_answers(cutoff: float) -> list[Answer]:
        return list(pool.map(partial(try_engine, cutoff=cutoff), sheets, chunksize=10))

    def rival_answers(cutoff: float, name: str) -> list[Answer]:
        return [decide(RIVALS[name], found[name], cutoff) for found in evidence]

    def hetero_answers(cutoff: float) -> list[Answer]:
        return [decide(hetero_tests, found, cutoff) for found in hetero.values()]

    def alarm_rate(cutoff: float, answer_all: Callable) -> float:
        return float(np.mean([answer.alarm for answer in answer_all(cutoff)]))

    answer = {"engine": engine_answers}
    answer |= {name: partial(rival_answers, name=name) for name in RIVALS}
    rates = {name: partial(alarm_rate, answer_all=each) for name, each in answer.items()}
    shared, cutoffs = calibrate(rates)
    # It tests less than the others, so it must not change the rate they share.
    hetero_rate, hetero_cutoff = calibrate(
        {"hetero_tests": partial(alarm_rate, answer_all=hetero_answers)}, shared
    )
    cutoffs |= hetero_cutoff
    answer["hetero_tests"] = hetero_answers
    final = {name: answer[name](cutoff) for name, cutoff in cutoffs.items()}
    return {
        "tables": len(tables),
        "aimed_for": SHARED_RATE,
        "shared_rate": shared,
        "hetero_tests_rate": hetero_rate,
        "cutoffs": cutoffs,
        "alarm_rates": {n: float(np.mean([a.alarm for a in each])) for n, each in final.items()},
        "failed_tables": {n: sum(a.error is not None for a in each) for n, each in final.items()},
    }


def answer_tables(
    pool: ProcessPoolExecutor, tables: Tables, cutoffs: Mapping[str, float], for_hetero: set[str]
) -> dict[str, dict[str, Answer]]:
    """Every method's answer to every table of one size."""
    names, sheets = list(tables), list(tables.values())
    engine = pool.map(partial(try_engine, cutoff=cutoffs["engine"]), sheets, chunksize=10)
    answers = {"engine": dict(zip(names, engine, strict=True))}
    evidence = dict(zip(names, pool.map(find_rival_evidence, sheets, chunksize=10), strict=True))
    for rival, method in RIVALS.items():
        answers[rival] = {
            name: decide(method, found[rival], cutoffs[rival]) for name, found in evidence.items()
        }
    chosen = {name: development_rows(tables[name]) for name in names if name in for_hetero}
    answers["hetero_tests"] = {
        name: decide(hetero_tests, found, cutoffs["hetero_tests"])
        for name, found in hetero_tests.find_evidence(chosen).items()
    }
    return answers


def by_size(tables: Tables) -> dict[int, dict[str, pd.DataFrame]]:
    groups: dict[int, dict[str, pd.DataFrame]] = {}
    for name, table in tables.items():
        groups.setdefault(development_size(table), {})[name] = table
    return dict(sorted(groups.items()))


def answer_everything(
    pool: ProcessPoolExecutor, tables: Tables, labels: list[dict], cutoffs: Mapping[int, dict]
) -> dict[str, dict[str, Answer]]:
    for_hetero = {
        label["id"]
        for label in labels
        if (label["true_causes"] or ["none"])[0] in hetero_tests.CASES
    }
    answers: dict[str, dict[str, Answer]] = {name: {} for name in (*METHODS, "hetero_tests")}
    for size, group in by_size(tables).items():
        found = answer_tables(pool, group, cutoffs[size]["cutoffs"], for_hetero)
        for method, each in found.items():
            answers[method] |= each
    return answers


def score_everything(
    answers: Mapping[str, Mapping[str, Answer]], tables: Tables, labels: list[dict]
) -> dict[str, pd.DataFrame]:
    """The main table and the one by strength, each with heteroTests kept apart."""
    sizes = {name: development_size(table) for name, table in tables.items()}
    results = {}
    for title, by_strength in [("main", False), ("by_strength", True)]:
        sheets = []
        for method in METHODS:
            sheet = score(answers[method], labels, sizes, by_strength=by_strength)
            sheets.append(sheet.assign(method=method))
        results[title] = pd.concat(sheets, ignore_index=True)
        hetero_labels = [label for label in labels if label["id"] in answers["hetero_tests"]]
        results[f"hetero_{title}"] = score(
            answers["hetero_tests"], hetero_labels, sizes, score_fix=False, by_strength=by_strength
        ).assign(method="hetero_tests")
    return results


def count_failures(answers: Mapping[str, Mapping[str, Answer]]) -> str:
    lines = []
    for method, each in answers.items():
        failed = sum(answer.error is not None for answer in each.values())
        lines.append(f"{method}: failed on {failed} of {len(each)} tables")
    return "\n".join(lines)
