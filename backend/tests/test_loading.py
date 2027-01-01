import hashlib

import pandas as pd
import pytest

from autoinsight.engine import loading
from autoinsight.engine.errors import DatasetError


@pytest.mark.parametrize(
    ("content", "code"),
    [
        ("\n\n", "empty_file"),
        ("a,b\n", "no_rows"),
        ("a\n \n", "no_rows"),
        ("a,b\n1,2\n3\n", "uneven_rows"),
        ("a,b\n1,2\n3,4,5\n", "uneven_rows"),
        ('a,b\n1,"2\n3,4\n', "unreadable_csv"),
        (b"PK\x03\x04\x14\x00\x06\x00", "not_a_csv"),  # how an Excel file starts
    ],
)
def test_bad_files_give_a_clear_error(load, content, code):
    with pytest.raises(DatasetError) as error:
        load(content)
    assert error.value.code == code


def test_error_names_the_line(load):
    with pytest.raises(DatasetError, match="line 3 has 3 values, but the header has 2 columns"):
        load("a,b\n1,2\n3,4,5\n")


def test_limits(load, monkeypatch):
    monkeypatch.setattr(loading, "MAX_ROWS", 2)
    assert len(load("a\n1\n2\n").table) == 2
    with pytest.raises(DatasetError) as error:
        load("a\n1\n2\n3\n")
    assert error.value.code == "too_many_rows"
    monkeypatch.setattr(loading, "MAX_BYTES", 3)
    with pytest.raises(DatasetError) as error:
        load("a\n1\n2\n")
    assert error.value.code == "file_too_large"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_encodings(load, encoding):
    dataset = load("città,prix €\né,1\n".encode(encoding))
    assert list(dataset.table.columns) == ["città", "prix €"]
    assert dataset.table["città"][0] == "é"


@pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
def test_delimiters(load, delimiter):
    text = 'a,b\n"x, y; z",1\nplain,2\n'.replace("a,b", f"a{delimiter}b")
    text = text.replace('",1', f'"{delimiter}1').replace("plain,2", f"plain{delimiter}2")
    dataset = load(text)
    assert dataset.delimiter == delimiter
    assert dataset.table["a"].tolist() == ["x, y; z", "plain"]


def test_quoted_line_breaks_and_windows_line_endings(load):
    table = load('a,b\r\n"one\r\ntwo",1\r\nthree,2\r\n').table
    assert len(table) == 2
    assert table["b"].tolist() == ["1", "2"]


def test_saves_an_exact_copy_and_matching_parquet(load):
    content = "code,x\n007, 5 \n010,\n"
    dataset = load(content)
    assert dataset.sha256 == hashlib.sha256(content.encode()).hexdigest()
    folder = dataset.parquet_path.parent
    assert folder.name == dataset.sha256
    assert sorted(file.name for file in folder.iterdir()) == ["data.parquet", "original.csv"]
    assert (folder / "original.csv").read_text() == content
    pd.testing.assert_frame_equal(pd.read_parquet(dataset.parquet_path), dataset.table)
    assert dataset.table["code"].tolist() == ["007", "010"]


@pytest.mark.parametrize("delimiter", [",", ";", "\t", "|"])
def test_rows_of_empty_cells_are_kept(load, delimiter):
    table = load(f"a{delimiter}b\n1{delimiter}2\n{delimiter}\n3{delimiter}4\n").table
    assert len(table) == 3
    assert table.iloc[1].isna().all()
