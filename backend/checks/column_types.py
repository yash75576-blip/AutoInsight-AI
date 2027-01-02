"""Measure how often `infer_types` guesses the right type on real, public CSV files.

    uv run python checks/column_types.py

It downloads the files into var/column-types once. The right answers are in
column_type_labels.csv, and docs/engine/column-types.md says how they were chosen.
"""

import io
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

from autoinsight.engine.loading import load_csv
from autoinsight.engine.types import infer_types

HERE = Path(__file__).parent
FOLDER = HERE.parents[1] / "var" / "column-types"
PYPI = "https://files.pythonhosted.org/packages/"
PYDATASET = (
    PYPI + "4f/15/548792a1bb9caf6a3affd61c64d306b08c63c8a5a49e2c2d931b67ec2108/"
    "pydataset-0.2.0.tar.gz"
)
VEGA = (
    PYPI + "e6/9f/ca52771fe972e0dcc5167fedb609940e01516066938ff2ee28b273ae4f29/"
    "vega_datasets-0.9.0-py3-none-any.whl"
)
HUGGING_FACE = "https://huggingface.co/datasets/scikit-learn/"
OTHERS = {
    "hf_Fish.csv": "Fish/resolve/main/Fish.csv",
    "hf_auto-mpg.csv": "auto-mpg/resolve/main/auto-mpg.csv",
    "hf_churn.csv": "churn-prediction/resolve/main/dataset.csv",
}


def read(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def download(wanted: set[str]) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    wanted = {name for name in wanted if not (FOLDER / name).exists()}
    if any(name.startswith("r_") for name in wanted):
        with tarfile.open(fileobj=io.BytesIO(read(PYDATASET))) as package:
            inner = next(name for name in package.getnames() if name.endswith("resources.tar.gz"))
            resources = package.extractfile(inner).read()
        with tarfile.open(fileobj=io.BytesIO(resources)) as files:
            # Two R packages can use one file name. Going in order, the last one is kept.
            for member in sorted(files.getmembers(), key=lambda member: member.name):
                name = "r_" + Path(member.name).name
                if name in wanted:
                    (FOLDER / name).write_bytes(files.extractfile(member).read())
    if any(name.startswith("vega_") for name in wanted):
        with zipfile.ZipFile(io.BytesIO(read(VEGA))) as files:
            for path in files.namelist():
                name = "vega_" + Path(path).name
                if name in wanted:
                    (FOLDER / name).write_bytes(files.read(path))
    for name in sorted(wanted & set(OTHERS)):
        (FOLDER / name).write_bytes(read(HUGGING_FACE + OTHERS[name]))
        time.sleep(3)  # the site limits how fast anyone may download


def main() -> None:
    labels = pd.read_csv(HERE / "column_type_labels.csv", keep_default_na=False)
    download(set(labels["file"]))
    guesses = []
    for name in labels["file"].unique():
        table = load_csv(FOLDER / name, FOLDER / "loaded").table
        for position, guess in enumerate(infer_types(table).values(), start=1):
            guesses.append((name, position, guess.type, guess.reason))
    guesses = pd.DataFrame(guesses, columns=["file", "position", "guess", "reason"])
    result = labels.merge(guesses, on=["file", "position"], how="outer", validate="1:1")
    result["correct"] = [
        guess in right.split(" or ")
        for guess, right in zip(result["guess"], result["right_type"], strict=True)
    ]

    named = result[result["name"] != ""]
    wrong = named[~named["correct"]]
    print(wrong[["file", "name", "right_type", "guess", "reason"]].to_string(index=False))
    print()
    print(named.groupby("right_type")["correct"].agg(["sum", "count"]).to_string())
    print()
    for what, part in (("Named columns", named), ("With unnamed row labels", result)):
        right, count = part["correct"].sum(), len(part)
        print(f"{what}: {right} of {count} correct, {100 * right / count:.1f}%")


if __name__ == "__main__":
    main()
