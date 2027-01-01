"""Extra comparison: the R package heteroTests, which only looks for uneven noise.

It cannot name a curve or linked errors, so its scores go in their own table.
"""

import os
import shutil
import subprocess
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from study_a.separate_tests import FIXES, Answer, valid

CASES = {"none", "shape", "spread"}  # the cases it is scored on
SCRIPT = Path(__file__).with_suffix(".R")


@dataclass(frozen=True)
class Evidence:
    white: float
    koenker: float


def find_evidence(
    tables: Mapping[str, tuple[pd.DataFrame, np.ndarray]],
) -> dict[str, Evidence | Answer]:
    """All tables at once, because starting R is slow.

    Each ID has its inputs and target, which must be the development rows, in time order. If
    heteroTests fails on a table, its place holds a failed answer instead.
    """
    if not tables:
        return {}
    rscript = find_rscript()
    if rscript is None:
        raise FileNotFoundError("Rscript was not found. Install R, or set RSCRIPT to its path")
    rows = [inputs.assign(y=target, id=name) for name, (inputs, target) in tables.items()]
    with TemporaryDirectory() as folder:
        source, result = Path(folder, "tables.csv"), Path(folder, "p_values.csv")
        pd.concat(rows).to_csv(source, index=False)
        command = [rscript, "--no-environ", "--no-init-file", str(SCRIPT), str(source), str(result)]
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f"heteroTests failed:\n{done.stderr}")
        found = pd.read_csv(result, dtype={"id": str}).set_index("id")
    if set(found.index) != set(tables) or not found.index.is_unique:
        raise RuntimeError("heteroTests did not return exactly one answer per table")
    return {
        name: Evidence(row.white, row.koenker) if pd.isna(row.error) else Answer.failed(row.error)
        for name, row in found.iterrows()
    }


def decide(evidence: Evidence, cutoff: float) -> Answer:
    p_values = [valid(evidence.white, "white"), valid(evidence.koenker, "koenker")]
    if min(p_values) < cutoff:
        return Answer("spread", FIXES["spread"], ("spread",))  # the fix is never scored
    return Answer(None, None, ())


def find_rscript() -> str | None:
    """RSCRIPT if it is set, then the usual places. On Windows, R does not add itself to PATH."""
    if chosen := os.environ.get("RSCRIPT") or shutil.which("Rscript"):
        return chosen
    folders = [
        Path(os.environ[name], *rest)
        for name, *rest in [("PROGRAMFILES",), ("LOCALAPPDATA", "Programs")]
        if name in os.environ
    ]
    versions = [path for folder in folders for path in folder.glob("R/R-*/bin/Rscript.exe")]
    return str(max(versions, key=version_number)) if versions else None


def version_number(path: Path) -> tuple[int, ...]:
    digits = path.parts[-3].removeprefix("R-").split(".")
    return tuple(int(part) for part in digits if part.isdigit())
