"""Turn an uploaded CSV into a clean table of text, or explain why that is not possible.

Nothing here guesses what a column means. Every cell stays text, so a wrong guess made later
can be corrected without uploading the file again.
"""

import csv
import hashlib
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from autoinsight.engine.errors import DatasetError

MAX_BYTES = 50 * 1024 * 1024
MAX_ROWS = 200_000
DELIMITERS = (",", ";", "\t", "|")
SAMPLE_LINES = 200


@dataclass
class Dataset:
    filename: str
    sha256: str
    encoding: str
    delimiter: str
    table: pd.DataFrame  # every column is text, and empty cells are missing
    parquet_path: Path
    renamed_columns: dict[str, str] = field(default_factory=dict)  # new name -> name in the file


def load_csv(path: Path | str, storage_dir: Path | str, filename: str | None = None) -> Dataset:
    """Read a CSV and save two copies in `storage_dir/<sha256>/`: the original and a Parquet file.

    Raises DatasetError, with a message for the user, if the file cannot be used.
    """
    path = Path(path)
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise DatasetError(
            "file_too_large",
            f"This file is {size / 1024**2:.1f} MB. The limit is {MAX_BYTES // 1024**2} MB.",
        )
    if size == 0:
        raise DatasetError("empty_file", "This file is empty.")

    encoding = detect_encoding(path)
    delimiter = detect_delimiter(path, encoding)
    header = _check_rows(path, encoding, delimiter)
    names, renamed = clean_names(header)
    table = _read_table(path, encoding, delimiter, names)
    if table.empty:  # the only rows held nothing but spaces, which pandas skips
        raise DatasetError("no_rows", "This file has column names but no rows of data.")

    sha256 = _hash_file(path)
    folder = Path(storage_dir) / sha256
    folder.mkdir(parents=True, exist_ok=True)
    _save(folder / "original.csv", lambda target: shutil.copyfile(path, target))
    parquet_path = folder / "data.parquet"
    _save(parquet_path, lambda target: table.to_parquet(target, index=False))

    return Dataset(
        filename=filename or path.name,
        sha256=sha256,
        encoding=encoding,
        delimiter=delimiter,
        table=table,
        parquet_path=parquet_path,
        renamed_columns=renamed,
    )


def detect_encoding(path: Path) -> str:
    """Find out how the file's bytes map to letters."""
    with open(path, "rb") as file:
        start = file.read(4096)
    if start.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    elif b"\x00" in start:
        # Text files do not contain zero bytes. Excel files, images and programs do.
        raise DatasetError(
            "not_a_csv",
            "This does not look like a CSV file. Export your data as CSV and try again.",
        )
    else:
        encoding = "utf-8-sig"  # also reads plain UTF-8

    if _can_decode(path, encoding):
        return encoding
    if encoding == "utf-16":
        raise DatasetError("not_a_csv", "This file is damaged or is not a CSV file.")
    # Older Windows programs save in cp1252. Latin-1 accepts any byte, so it is the last resort.
    return "cp1252" if _can_decode(path, "cp1252") else "latin-1"


def _can_decode(path: Path, encoding: str) -> bool:
    try:
        with open(path, encoding=encoding, newline="") as file:
            while file.read(1024 * 1024):
                pass
    except UnicodeError:
        return False
    return True


def detect_delimiter(path: Path, encoding: str) -> str:
    """Pick the separator that splits the most rows into the same number of cells as the header."""
    with open(path, encoding=encoding, newline="") as file:
        lines = [line for _, line in zip(range(SAMPLE_LINES), file, strict=False)]

    best, best_score = ",", (0.0, 0)
    for delimiter in DELIMITERS:
        try:
            widths = [len(row) for row in csv.reader(lines, delimiter=delimiter) if row]
        except csv.Error:
            continue
        if not widths or widths[0] < 2:
            continue  # this character is not in the header, so it is not the separator
        score = (sum(width == widths[0] for width in widths) / len(widths), widths[0])
        if score > best_score:
            best, best_score = delimiter, score
    return best


def _check_rows(path: Path, encoding: str, delimiter: str) -> list[str]:
    """Read the file once to check its shape, and return the header.

    pandas fills short rows with blanks without saying so. That can hide a broken file, so
    every row must have as many cells as the header.
    """
    header: list[str] | None = None
    rows = 0
    try:
        with open(path, encoding=encoding, newline="") as file:
            reader = csv.reader(file, delimiter=delimiter, strict=True)
            for row in reader:
                if not row:
                    continue  # a blank line
                if header is None:
                    header = row
                    continue
                rows += 1
                if len(row) != len(header):
                    raise DatasetError(
                        "uneven_rows",
                        f"The row ending on line {reader.line_num} has {len(row)} values, "
                        f"but the header has {len(header)} columns.",
                    )
                if rows > MAX_ROWS:
                    raise DatasetError(
                        "too_many_rows", f"This file has more than {MAX_ROWS:,} rows."
                    )
    except csv.Error as error:
        raise DatasetError(
            "unreadable_csv", f"The file could not be read near line {reader.line_num}: {error}."
        ) from error

    if header is None:
        raise DatasetError("empty_file", "This file has no data in it.")
    if rows == 0:
        raise DatasetError("no_rows", "This file has column names but no rows of data.")
    return header


def clean_names(header: list[str]) -> tuple[list[str], dict[str, str]]:
    """Give every column a unique, non-empty name. Also return the names that had to change."""
    stripped = [name.strip() for name in header]
    used = {name for name in stripped if name}
    seen: set[str] = set()
    names: list[str] = []
    renamed: dict[str, str] = {}
    for position, original in enumerate(stripped, start=1):
        name = original
        if not original or original in seen:
            base = original or f"column_{position}"
            name, number = base, 1
            while name in used:
                number += 1
                name = f"{base} ({number})"
            renamed[name] = original
        seen.add(original)
        used.add(name)
        names.append(name)
    return names, renamed


def _read_table(path: Path, encoding: str, delimiter: str, names: list[str]) -> pd.DataFrame:
    table = pd.read_csv(
        path, encoding=encoding, sep=delimiter, header=0, names=names, index_col=False, dtype="str"
    )
    # Cells holding only spaces are empty too.
    for name in names:
        text = table[name].str.strip()
        table[name] = text.mask(text == "")
    return table


def _hash_file(path: Path) -> str:
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _save(target: Path, write) -> None:
    """Write under a temporary name first, so a crash never leaves half a file behind."""
    temporary = target.with_name(target.name + f".{os.getpid()}.tmp")
    try:
        write(temporary)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
