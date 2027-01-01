import pandas as pd
import pytest

from autoinsight.engine.types import convert, infer_type

N = 60
CASES = {
    # name: (values, expected type)
    "price": ([f"{i * 37.5 + 100}" for i in range(N)], "number"),
    "rooms": ([str(i % 5 + 1) for i in range(N)], "number"),
    "change": ([f"{i - 30}" for i in range(0, 2 * N, 2)], "number"),
    "income": ([f"{i + 1},{i:03}" for i in range(N)], "number"),
    "weight_kg": ([f"{i},{i % 10}5" for i in range(N)], "number"),
    "tiny": ([f"{i + 1}e-5" for i in range(N)], "number"),
    "year": ([str(1960 + i) for i in range(N)], "number"),
    "population": ([str((i * 7919) % 100003 + 500) for i in range(N)], "number"),
    "paid": ([f"{i * 3}" for i in range(N)], "number"),
    "city": (["Pune", "Delhi", "Mysuru"] * 20, "category"),
    "grade": (["A", "B", "C", "D"] * 15, "category"),
    "postcode": ([f"0{5600 + i % 9}" for i in range(N)], "category"),
    "shop": ([f"shop {i % 25}" for i in range(N)], "category"),
    "answer": (["yes", "no"] * 30, "boolean"),
    "flag": (["True", "FALSE"] * 30, "boolean"),
    "bought": (["0", "1"] * 30, "boolean"),
    "iso_date": ([f"2025-01-{i % 28 + 1:02}" for i in range(N)], "date"),
    "iso_time": ([f"2025-01-02T10:{i:02}:00Z" for i in range(N)], "date"),
    "indian_date": ([f"{i % 28 + 1:02}/03/2025" for i in range(N)], "date"),
    "us_date": ([f"03/{i % 28 + 1:02}/2025" for i in range(N)], "date"),
    "month_name": ([f"{i % 28 + 1} Mar 2025" for i in range(N)], "date"),
    "month_first_name": ([f"Mar {i % 28 + 1} 2025" for i in range(N)], "date"),
    "dotted_date": ([f"{i % 28 + 1:02}.03.2025" for i in range(N)], "date"),
    "review": (
        [f"Visit {i}: the room was clean and the staff were kind to us" for i in range(N)],
        "text",
    ),
    "full_name": ([f"Person Number{i}" for i in range(N)], "text"),
    "house_id": ([str(1000 + i * 3) for i in range(N)], "identifier"),
    "customerId": ([str(i % 12) for i in range(N)], "identifier"),
    "row": ([str(i + 1) for i in range(N)], "identifier"),
    "order_ref": ([f"ORD-{i * 7:05}" for i in range(N)], "identifier"),
    "email": ([f"user{i}@example.com" for i in range(N)], "identifier"),
}


@pytest.mark.parametrize("name", CASES)
def test_type_guess(name):
    values, expected = CASES[name]
    guess = infer_type(pd.Series(values, name=name, dtype="str"))
    assert guess.type == expected, guess.reason


def read(values, column_type):
    return convert(pd.Series(values, dtype="str"), column_type).tolist()


def test_number_formats():
    assert read(["1,200", "3,400.5", "7"], "number") == [1200, 3400.5, 7]
    assert read(["1,200", "3,5", "7"], "number") == [1.2, 3.5, 7]


def test_date_order_is_worked_out_from_the_whole_column():
    assert read(["03/04/2025", "25/04/2025"], "date")[0] == pd.Timestamp("2025-04-03")
    assert read(["03/04/2025", "04/25/2025"], "date")[0] == pd.Timestamp("2025-03-04")


def test_dates_that_fit_both_orders_say_so():
    guess = infer_type(pd.Series(["03/04/2025", "05/06/2025"], name="when", dtype="str"))
    assert "They also fit month/day/year" in guess.reason


def test_user_can_override_the_guess():
    assert read(["007", "010"], "number") == [7, 10]
    with pytest.raises(ValueError):
        read(["1"], "colour")


@pytest.mark.parametrize("scrap", ["/1", "0000-01-01", "-1", "1/"])
def test_scraps_are_not_dates(scrap):
    assert infer_type(pd.Series([scrap], name="x", dtype="str")).type != "date"
