"""Make the practice data: made-up tables where we know what is wrong.

This file is public, and so is its seed. The final data is made by separate, private code.

    python -m study_a.practice ../var/study-a-practice
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PRACTICE_SEED = 2027
DEVELOPMENT_ROWS = (200, 1000)  # the rows the methods see
DEVELOPMENT_SHARE = 0.8  # the engine keeps the latest 20% as its test set
COEFFICIENTS = (1.0, -0.7, 0.5, 0.3)

# How far each curve is from the straight line, compared with the size of the noise.
CURVE_STRENGTHS = (0.25, 0.5, 1.0)
SPREAD_STRENGTHS = (0.2, 0.4, 0.8)
TIME_STRENGTHS = (0.2, 0.4, 0.7)  # how much of each error carries over to the next row

# Each curve, and the fixes that suit it: those that can follow more than half of it. A test checks
# this. Curves that need log_target are left out, because they also cause uneven noise.
CURVES = {
    "hinge": (lambda x: np.maximum(x[:, 0], 0), ["squared_terms", "spline"]),
    "levelling_off": (lambda x: np.tanh(x[:, 0] + 1), ["squared_terms", "spline"]),
    "s_shape": (lambda x: np.tanh(2 * x[:, 0]), ["spline"]),
    "product": (lambda x: x[:, 0] * x[:, 1], ["interaction"]),
}
SPREADS = {
    "gradual": lambda x, strength: np.exp(strength * x[:, 1]),
    "two_groups": lambda x, strength: np.where(x[:, 1] > 0, 1 + 2 * strength, 1.0),
}


def make_inputs(rng: np.random.Generator, rows: int) -> np.ndarray:
    """Four inputs: a normal one, one related to it, a flat one and a lopsided one."""
    first = rng.normal(size=rows)
    related = 0.3 * first + np.sqrt(1 - 0.3**2) * rng.normal(size=rows)
    flat = rng.uniform(-np.sqrt(3), np.sqrt(3), size=rows)
    lopsided = (rng.gamma(4, size=rows) - 4) / 2
    return np.column_stack([first, related, flat, lopsided])


def missed_by_a_line(x: np.ndarray, values: np.ndarray) -> np.ndarray:
    """The part of a curve that no straight line in the inputs can follow, scaled to size 1."""
    line = np.column_stack([np.ones(len(x)), x])
    rest = values - line @ np.linalg.lstsq(line, values, rcond=None)[0]
    return rest / rest.std()


def make_table(
    rng: np.random.Generator, rows: int, case: str, form: str = "", strength: float = 0.0
) -> pd.DataFrame:
    """One table. `case` is none, shape, spread or time."""
    x = make_inputs(rng, rows)
    noise = rng.normal(size=rows)
    curve = np.zeros(rows)
    if case == "shape":
        curve = strength * missed_by_a_line(x, CURVES[form][0](x))
    elif case == "spread":
        size = SPREADS[form](x, strength)
        noise = noise * size / np.sqrt(np.mean(size**2))
    elif case == "time":
        for row in range(1, rows):
            noise[row] = strength * noise[row - 1] + np.sqrt(1 - strength**2) * noise[row]
    elif case != "none":
        raise ValueError(f"Unknown case: {case}")
    table = pd.DataFrame(x, columns=[f"x{number}" for number in range(1, x.shape[1] + 1)])
    table.insert(0, "time", np.arange(1, rows + 1))
    table["y"] = x @ np.array(COEFFICIENTS) + curve + noise
    return table


def settings() -> list[tuple[str, str, float]]:
    """Every problem in the practice data: case, form and strength."""
    return (
        [("shape", form, strength) for form in CURVES for strength in CURVE_STRENGTHS]
        + [("spread", form, strength) for form in SPREADS for strength in SPREAD_STRENGTHS]
        + [("time", "", strength) for strength in TIME_STRENGTHS]
    )


def make_practice(
    repeats: int = 10, clean: int = 100, seed: int = PRACTICE_SEED
) -> tuple[dict[str, pd.DataFrame], list[dict]]:
    """Tables and labels, in a shuffled order so that an ID gives nothing away."""
    rng = np.random.default_rng(seed)
    plan = [
        (rows, *setting)
        for rows in DEVELOPMENT_ROWS
        for setting in [("none", "", 0.0)] * clean + settings() * repeats
    ]
    tables, labels = {}, []
    for number, place in enumerate(rng.permutation(len(plan)), start=1):
        rows, case, form, strength = plan[place]
        name = f"p-{number:04d}"
        tables[name] = make_table(rng, round(rows / DEVELOPMENT_SHARE), case, form, strength)
        labels.append(
            {
                "id": name,
                "true_causes": [] if case == "none" else [case],
                "acceptable_fixes": CURVES[form][1] if case == "shape" else [],
                "form": form or None,
                "strength": strength or None,
            }
        )
    return tables, labels


def main(folder: str) -> None:
    target = Path(folder)
    target.mkdir(parents=True, exist_ok=False)  # never mix two versions of the data
    tables, labels = make_practice()
    for name, table in tables.items():
        table.to_csv(target / f"{name}.csv", index=False)
    (target / "labels.json").write_text(json.dumps(labels, indent=1), encoding="utf-8")
    print(f"Wrote {len(tables)} practice tables to {target}")


if __name__ == "__main__":
    main(sys.argv[1])
