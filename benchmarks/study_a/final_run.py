"""The final run: set the cut-offs on clean tables, then score every method once.

    python -m study_a.final_run cutoffs <calibration folder> <new cut-offs file>
    python -m study_a.final_run score <final folder> <cut-offs file> <new results folder>

Each folder holds one CSV per table and a labels.json, in the format practice.py writes. This file
holds no settings or seeds. Keep the folders, and the results, outside the repository.
"""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from study_a.every_method import (
    NOTES,
    answer_everything,
    by_size,
    count_failures,
    score_everything,
    set_cutoffs,
    start_workers,
)
from study_a.scoring import SHARED_RATE


def read_folder(folder: Path) -> tuple[dict[str, pd.DataFrame], list[dict]]:
    """Every table and label. Stops on any mistake, before a method has seen anything."""
    labels = json.loads((folder / "labels.json").read_text(encoding="utf-8"))
    names = [label["id"] for label in labels]
    files = {path.stem: path for path in folder.glob("*.csv")}
    if not names or len(set(names)) != len(names) or set(names) != set(files):
        raise ValueError(f"{folder}: the labels and the CSV files do not match one to one")
    tables = {}
    for name in names:
        table = pd.read_csv(files[name])
        if not {"time", "y"} < set(table.columns):
            raise ValueError(f"{name}: needs time, y and at least one input")
        numbers = all(pd.api.types.is_numeric_dtype(table[column]) for column in table)
        if not numbers or not np.isfinite(table.to_numpy(dtype=float)).all():
            raise ValueError(f"{name}: every value must be a number, with none missing")
        if not table["time"].is_unique:
            raise ValueError(f"{name}: two rows have the same time")
        tables[name] = table
    return tables, labels


def inputs_of(tables: dict[str, pd.DataFrame]) -> list[str]:
    """The input columns, which must be the same in every table of one size."""
    kinds = {tuple(column for column in table if column != "time") for table in tables.values()}
    if len(kinds) != 1:
        raise ValueError("Tables of the same size must have the same columns")
    return list(kinds.pop())


def write_cutoffs(folder: Path, target: Path) -> None:
    if target.exists():
        raise FileExistsError(f"{target} exists. Cut-offs are never overwritten")
    tables, labels = read_folder(folder)
    if any(label["true_causes"] for label in labels):
        raise ValueError("Cut-offs may only be set on clean tables")
    sizes = by_size(tables)
    columns = {size: inputs_of(group) for size, group in sizes.items()}
    cutoffs = {}
    with start_workers() as pool:
        for size, group in sizes.items():
            cutoffs[size] = {"columns": columns[size], **set_cutoffs(pool, group)}
            print(f"{size} rows: {json.dumps(cutoffs[size])}", flush=True)
            if cutoffs[size]["shared_rate"] > SHARED_RATE:
                print(f"NOTE: at {size} rows a method could not get down to {SHARED_RATE:.0%}")
    with target.open("x", encoding="utf-8") as file:
        json.dump(cutoffs, file, indent=1)


def write_scores(folder: Path, cutoffs_file: Path, results: Path) -> None:
    saved = json.loads(cutoffs_file.read_text(encoding="utf-8"))
    cutoffs = {int(size): values for size, values in saved.items()}
    tables, labels = read_folder(folder)
    for size, group in by_size(tables).items():
        if size not in cutoffs:
            raise ValueError(f"There are no cut-offs for tables with {size} rows")
        if inputs_of(group) != cutoffs[size]["columns"]:
            raise ValueError(f"{size} rows: the columns differ from the calibration tables")
    results.mkdir(parents=True, exist_ok=False)  # the final set is run once
    with start_workers() as pool:
        answers = answer_everything(pool, tables, labels, cutoffs)

    rows = [
        {"id": name, "method": method, **asdict(answer), "findings": " ".join(answer.findings)}
        for method, each in answers.items()
        for name, answer in each.items()
    ]
    pd.DataFrame(rows).to_csv(results / "answers.csv", index=False)  # saved before scoring
    for title, sheet in score_everything(answers, tables, labels).items():
        sheet.to_csv(results / f"{title}.csv", index=False)
    summary = f"{NOTES}\n\n{count_failures(answers)}\n"
    (results / "notes.txt").write_text(summary, encoding="utf-8")
    print(summary)


def main() -> None:
    parser = argparse.ArgumentParser(description="Study A final run")
    commands = parser.add_subparsers(dest="command", required=True)
    setting = commands.add_parser("cutoffs", help="set the cut-offs on clean tables")
    setting.add_argument("folder", type=Path)
    setting.add_argument("target", type=Path)
    scoring = commands.add_parser("score", help="score every method on the final tables")
    scoring.add_argument("folder", type=Path)
    scoring.add_argument("cutoffs", type=Path)
    scoring.add_argument("results", type=Path)
    chosen = parser.parse_args()
    if chosen.command == "cutoffs":
        write_cutoffs(chosen.folder, chosen.target)
    else:
        write_scores(chosen.folder, chosen.cutoffs, chosen.results)


if __name__ == "__main__":
    main()
