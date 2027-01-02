"""Shared by the tests of the app: example files, and a worker to do the jobs."""

import time

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from autoinsight.api.app import create_app

CSV = {"content-type": "text/csv"}


def open_app(root) -> TestClient:
    return TestClient(create_app(root), base_url="http://127.0.0.1")


def upload(app: TestClient, content: bytes, name: str = "houses.csv"):
    return app.post("/api/datasets", params={"filename": name}, content=content, headers=CSV)


def houses(n: int = 200) -> bytes:
    """Made-up houses. `tax` is calculated from the price, so it leaks the answer."""
    rng = np.random.default_rng(0)
    area = rng.uniform(40, 200, n).round(1)
    price = (area**2 / 50 + rng.normal(0, 70, n) + 100).round(1)
    table = pd.DataFrame(
        {
            "house_id": [f"H{number}" for number in range(n)],
            "area": area,
            "city": rng.choice(["Pune", "Delhi", "Mysuru"], n),
            "zone": rng.integers(1, 5, n),
            "price": price,
            "costly": np.where(price > 400, "yes", "no"),
            "tax": (price * 0.05 + rng.normal(0, 0.2, n)).round(3),
        }
    )
    return table.to_csv(index=False).encode()


def slow_table() -> bytes:
    """Large enough that one random forest takes seconds to train."""
    rng = np.random.default_rng(0)
    table = pd.DataFrame(rng.normal(size=(20_000, 12)).round(3)).add_prefix("x")
    table["y"] = (table["x0"] + rng.normal(size=len(table))).round(3)
    return table.to_csv(index=False).encode()


def wait_until(check, seconds: float = 60):
    """Ask again and again until the answer is useful, and return it."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if answer := check():
            return answer
        time.sleep(0.05)
    raise AssertionError(f"Nothing happened within {seconds} seconds")


def when_idle(app: TestClient, run_id: int) -> dict:
    """Wait for the run's last job to end."""

    def check():
        run = app.get(f"/api/runs/{run_id}").json()
        return run if run["job"]["status"] not in ("queued", "running") else None

    return wait_until(check)
