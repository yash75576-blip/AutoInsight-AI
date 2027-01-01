"""The 12 awkward CSVs from the plan. Each must give a correct profile or a clear error."""

import pytest

from autoinsight.engine.errors import DatasetError
from autoinsight.engine.profiling import profile
from autoinsight.engine.task import suggest_task


def columns_of(result):
    return {column["name"]: column for column in result["columns"]}


def codes_of(result):
    return {(warning["code"], warning["column"]) for warning in result["warnings"]}


def test_01_empty_file(load):
    with pytest.raises(DatasetError) as error:
        load("")
    assert error.value.code == "empty_file"


def test_02_one_column(load):
    result = profile(load("price\n10\n20\n30\n"), 1)
    assert result["n_columns"] == 1
    assert result["n_rows"] == 3
    assert columns_of(result)["price"]["stats"]["mean"] == 20


def test_03_all_missing(load):
    result = profile(load("a,b\n1,\n2,\n3,NA\n"), 1)
    column = columns_of(result)["b"]
    assert (column["missing"], column["missing_percent"], column["unique"]) == (3, 100.0, 0)
    assert ("high_missing", "b") in codes_of(result)


def test_04_mixed_types(load):
    rows = [str(number * 3) for number in range(39)] + ["unknown"]
    result = profile(load("amount,x\n" + "".join(f"{row},a\n" for row in rows)), 1)
    column = columns_of(result)["amount"]
    assert column["type"] == "number"
    assert column["reason"] == "39 of 40 values are numbers"
    assert column["missing"] == 1
    assert ("unreadable_values", "amount") in codes_of(result)


def test_05_duplicate_headers(load):
    result = profile(load("a,a,,a (2)\n1,2,3,4\n5,6,7,8\n"), 1)
    names = [column["name"] for column in result["columns"]]
    assert names == ["a", "a (3)", "column_3", "a (2)"]
    assert ("renamed_column", "a (3)") in codes_of(result)
    assert columns_of(result)["a (3)"]["stats"]["min"] == 2


def test_06_semicolons_and_decimal_commas(load):
    dataset = load("area;price\n10,5;1,25\n20,5;3,75\n")
    assert dataset.delimiter == ";"
    columns = columns_of(profile(dataset, 1))
    assert columns["area"]["stats"]["mean"] == 15.5
    assert columns["price"]["stats"]["mean"] == 2.5


def test_07_latin_1_text(load):
    dataset = load("city,n\nMálaga,1\nKöln,2\n".encode("latin-1"))
    top = columns_of(profile(dataset, 1))["city"]["top_values"]
    assert {item["value"] for item in top} == {"Málaga", "Köln"}


def test_08_id_column(load):
    rows = "".join(f"H{number:04},{number % 7}\n" for number in range(50))
    result = profile(load("house,rooms\n" + rows), 1)
    assert columns_of(result)["house"]["type"] == "identifier"
    assert columns_of(result)["rooms"]["type"] == "number"
    assert ("likely_identifier", "house") in codes_of(result)


def test_09_dates_as_text(load):
    result = profile(load("sold,x\n25/12/2024,1\n01/02/2025,2\n14/02/2025,3\n"), 1)
    column = columns_of(result)["sold"]
    assert column["type"] == "date"
    assert column["date_range"] == {"min": "2024-12-25", "max": "2025-02-14"}


def test_10_two_thousand_columns(load):
    header = ",".join(f"c{number}" for number in range(2000))
    row = ",".join(str(number) for number in range(2000))
    result = profile(load(f"{header}\n{row}\n{row}\n"), 1)
    assert result["n_columns"] == 2000
    assert result["duplicate_rows"] == 1


def test_11_infinite_values(load):
    result = profile(load("x,y\n1,a\ninf,b\n-Infinity,c\n3,d\n"), 1)
    column = columns_of(result)["x"]
    assert column["missing"] == 2
    assert (column["stats"]["mean"], column["stats"]["max"]) == (2, 3)
    assert ("infinite_values", "x") in codes_of(result)


def test_12_one_class_target(load):
    dataset = load("x,bought\n1,yes\n2,yes\n3,yes\n")
    result = profile(dataset, 1)
    assert ("constant_column", "bought") in codes_of(result)
    with pytest.raises(DatasetError) as error:
        suggest_task(dataset.table["bought"], columns_of(result)["bought"]["type"])
    assert error.value.code == "constant_target"
