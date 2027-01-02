"""PRIVATE until the final run is finished. Makes the calibration and final data for Study A.

python make_data.py check-labels          checks the fix labels and the noise, makes no data
python make_data.py check-tables          makes throwaway tables and checks them
python make_data.py make <settings file>  makes the real data once, from the approved settings
"""

import hashlib
import json
import os
import secrets
import sys
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import distributions
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # one thread for each worker
sys.path.insert(0, str(HERE / "tagged-code" / "benchmarks"))

import numpy as np
import pandas as pd
from study_a.practice import DEVELOPMENT_SHARE, missed_by_a_line

FEWEST_YES_OR_NO = 20  # in the development rows, which are all the methods see


def make_inputs(rng, rows, yes_share):
    """Five kinds of input. The calibration, final clean and problem tables all use this."""
    main = rng.normal(size=rows)
    related = 0.5 * main + np.sqrt(1 - 0.5**2) * rng.normal(size=rows)
    flat = rng.uniform(-np.sqrt(3), np.sqrt(3), size=rows)
    lopsided = (rng.gamma(4, size=rows) - 4) / 2
    yes = (rng.random(rows) < yes_share).astype(float)
    return np.column_stack([main, related, flat, lopsided, yes])


# Each curve, and the fixes that suit it. `check` measures every one of these labels.
CURVES = {
    "u_shape": (lambda x: x[:, 0] ** 2, ["squared_terms", "spline"]),
    "late_bend": (lambda x: np.maximum(x[:, 2] - 0.6, 0), ["squared_terms", "spline"]),
    "step": (lambda x: (x[:, 0] > 0).astype(float), ["spline"]),
    "wave": (lambda x: np.sin(2 * x[:, 2]), ["spline"]),
    "product": (lambda x: x[:, 2] * x[:, 3], ["interaction"]),
    "group_slope": (lambda x: x[:, 0] * x[:, 4], ["interaction"]),
}
# Noise size. `ratio` compares the noisy end with the quiet end: one unit either side of the
# middle for gradual, two units out against the middle for both_ends, yes against no for groups.
SPREADS = {
    "gradual": lambda x, ratio: ratio ** (x[:, 2] / 2),
    "both_ends": lambda x, ratio: ratio ** (np.minimum(np.abs(x[:, 0]), 2) / 2),
    "yes_no_groups": lambda x, ratio: np.where(x[:, 4] == 1, ratio, 1.0),
}


def linked_noise(rng, rows, form, link):
    """Noise of size 1 whose neighbours have correlation `link`."""
    if form == "carry_over":
        noise = rng.normal(size=rows)
        for row in range(1, rows):
            noise[row] = link * noise[row - 1] + np.sqrt(1 - link**2) * noise[row]
        return noise
    weight = (1 - np.sqrt(1 - 4 * link**2)) / (2 * link)  # one_step: linked to one neighbour only
    fresh = rng.normal(size=rows + 1)
    return (fresh[1:] + weight * fresh[:-1]) / np.sqrt(1 + weight**2)


def make_table(rng, settings, size, case, form, strength):
    rows = round(size / DEVELOPMENT_SHARE)
    x = make_inputs(rng, rows, settings["yes_share"])
    low, high = settings["coefficient_range"]
    slopes = rng.uniform(low, high, size=x.shape[1]) * rng.choice([-1, 1], size=x.shape[1])
    curve, noise = np.zeros(rows), rng.normal(size=rows)
    if case == "shape":
        curve = strength * missed_by_a_line(x, CURVES[form][0](x)) * rng.choice([-1, 1])
    elif case == "spread":
        scale = SPREADS[form](x, strength)
        noise = noise * scale / np.sqrt(np.mean(scale**2))
    elif case == "time":
        noise = linked_noise(rng, rows, form, strength)
    elif case != "none":
        raise ValueError(case)
    y = x @ slopes + curve + noise
    order = rng.permutation(x.shape[1])  # so the position of a column gives nothing away
    table = pd.DataFrame(x[:, order], columns=[f"x{n}" for n in range(1, x.shape[1] + 1)])
    table.insert(0, "time", np.arange(1, rows + 1))
    table["y"] = y
    return table


def plan_of(settings, which):
    """Every table to make: size, case, form and strength."""
    plan = []
    for size in settings["development_rows"]:
        plan += [(size, "none", "", 0.0)] * settings[f"{which}_clean_per_size"]
        if which == "final":
            for case in ("shape", "spread", "time"):
                for form in settings[case]["forms"]:
                    for strength in settings[case]["strengths"]:
                        plan += [(size, case, form, strength)] * settings[
                            "tables_per_problem_setting"
                        ]
    return plan


def label_of(name, case, form, strength):
    return {
        "id": name,
        "true_causes": [] if case == "none" else [case],
        "acceptable_fixes": CURVES[form][1] if case == "shape" else [],
        "form": form or None,
        "strength": strength or None,
    }


def read_folder(folder):
    from study_a.final_run import read_folder as read  # slow to load, so not in every worker

    return read(folder)


def start_workers():
    return ProcessPoolExecutor(max(1, (os.cpu_count() or 2) // 2))


def problems_with(table, size):
    """Rules every table must follow. This never looks at how a method does."""
    inputs = table.drop(columns=["time", "y"]).iloc[:size]
    found = []
    if not np.isfinite(table.to_numpy(dtype=float)).all():
        found.append("a value is missing")
    vifs = np.diag(np.linalg.inv(np.corrcoef(inputs.to_numpy(), rowvar=False)))
    if vifs.max() >= 5:
        found.append("columns overlap too much")
    for column in inputs:
        if inputs[column].nunique() == 2 and inputs[column].value_counts().min() < FEWEST_YES_OR_NO:
            found.append("a yes/no column is too rare")
    return found


def write_one(job):
    settings, folder, name, seed, (size, case, form, strength) = job
    table = make_table(np.random.default_rng(seed), settings, size, case, form, strength)
    table.to_csv(Path(folder) / f"{name}.csv", index=False, lineterminator="\n")
    return [f"{name}: {problem}" for problem in problems_with(table, size)]


def write_set(pool, settings, which, secret, folder):
    """Each set has its own random stream, and each table its own seed within it."""
    folder.mkdir(parents=True, exist_ok=False)
    digest = hashlib.sha256(f"{secret}:{which}".encode()).digest()
    root = np.random.SeedSequence(int.from_bytes(digest, "big"))
    plan = plan_of(settings, which)
    order = np.random.default_rng(root.spawn(1)[0]).permutation(len(plan))
    jobs, labels = [], []
    for number, (place, seed) in enumerate(zip(order, root.spawn(len(plan)), strict=True), start=1):
        name = f"{which[0]}-{number:05d}"
        jobs.append((settings, str(folder), name, seed, plan[place]))
        labels.append(label_of(name, *plan[place][1:]))
    problems = [p for found in pool.map(write_one, jobs, chunksize=20) for p in found]
    (folder / "labels.json").write_text(
        json.dumps(labels, indent=1), encoding="utf-8", newline="\n"
    )
    return problems


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_fingerprint(home, settings_file):
    """The private list, and the one public number made from it."""
    files = [settings_file, Path(__file__).resolve()]
    files += sorted((home / "calibration").iterdir()) + sorted((home / "final").iterdir())
    private_list = {
        "libraries": dict(sorted((d.metadata["Name"], d.version) for d in distributions())),
        "python": sys.version,
        "files": {
            path.relative_to(home).as_posix() if path.is_relative_to(home) else path.name: sha256(
                path
            )
            for path in files
        },
    }
    target = home / "private-list.json"
    with target.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(private_list, file, indent=1)
    return sha256(target)


def make(draft):
    settings = json.loads(draft.read_text(encoding="utf-8"))
    final_settings = HERE / "settings.json"
    if settings.get("status") != "APPROVED":
        raise SystemExit("The settings are not approved yet")
    if final_settings.exists() or (HERE / "calibration").exists() or (HERE / "final").exists():
        raise SystemExit("The data has been made already. It is never made twice")
    settings["secret"] = secrets.token_hex(32)
    with final_settings.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(settings, file, indent=1)
    problems = []
    with start_workers() as pool:
        for which in ("calibration", "final"):
            problems += write_set(pool, settings, which, settings["secret"], HERE / which)
    for which in ("calibration", "final"):
        tables, labels = read_folder(HERE / which)
        print(f"{which}: {len(tables)} tables and {len(labels)} labels")
    if problems:
        raise SystemExit("Rules broken, so do not publish:\n" + "\n".join(problems[:20]))
    print("Fingerprint:", write_fingerprint(HERE, final_settings))


def share_followed(x, curve, extra):
    design = np.column_stack([np.ones(len(x)), x, extra])
    return 1 - (curve - design @ np.linalg.lstsq(design, curve, rcond=None)[0]).var()


def report(failures):
    print("FAILED:\n" + "\n".join(failures) if failures else "All checks passed")


def check_labels(settings):
    failures = []
    x = make_inputs(np.random.default_rng(1), 100_000, settings["yes_share"])
    numbers = x[:, :4]
    bends = [
        np.maximum(numbers[:, k] - knot, 0) ** 3
        for k in range(4)
        for knot in np.quantile(numbers[:, k], [0.1, 0.3, 0.5, 0.7, 0.9])
    ]
    terms = {
        "squared_terms": numbers**2,
        "spline": np.column_stack([numbers**2, *bends]),
        "interaction": np.column_stack(
            [x[:, a] * x[:, b] for a in range(5) for b in range(a + 1, 5)]
        ),
    }
    closest = 1.0
    for form in settings["shape"]["forms"]:
        curve = missed_by_a_line(x, CURVES[form][0](x))
        for fix, extra in terms.items():
            share = share_followed(x, curve, extra)
            closest = min(closest, abs(share - 0.5))
            if (share > 0.5) != (fix in CURVES[form][1]):
                failures.append(f"label {form}/{fix}: {share:.2f}")
    print(f"fix labels: closest to the 50% line is {closest:.2f} away")

    rng = np.random.default_rng(2)
    for form in settings["time"]["forms"]:
        for link in settings["time"]["strengths"]:
            noise = linked_noise(rng, 200_000, form, link)
            if abs(np.corrcoef(noise[1:], noise[:-1])[0, 1] - link) > 0.01:
                failures.append(f"time {form} {link}")
            if abs(noise.std() - 1) > 0.02:
                failures.append(f"time size {form} {link}")
    for form in settings["spread"]["forms"]:
        for ratio in settings["spread"]["strengths"]:
            size = SPREADS[form](x, ratio)
            if not size.std() > 0.05:
                failures.append(f"spread {form} {ratio}")

    report(failures)


def check_tables(settings):
    """Throwaway seeds. Prints passes and failures, without the settings."""
    import tempfile

    failures = []
    small = settings | {
        "calibration_clean_per_size": 60,
        "final_clean_per_size": 40,
        "tables_per_problem_setting": 6,
    }
    with tempfile.TemporaryDirectory() as place, start_workers() as pool:
        first, again = Path(place) / "one", Path(place) / "two"
        for home in (first, again):
            for which in ("calibration", "final"):
                failures += write_set(pool, small, which, "throwaway", home / which)
        for which in ("calibration", "final"):
            tables, _ = read_folder(first / which)
            if len(tables) != len(plan_of(small, which)):
                failures.append("wrong number of tables")
            names = sorted(path.name for path in (first / which).iterdir())
            if any(sha256(first / which / n) != sha256(again / which / n) for n in names):
                failures.append("the same secret gave different data")
            if len({tuple(t.columns) for t in tables.values()}) != 1:
                failures.append("columns differ")
            print(f"{which}: {len(tables)} throwaway tables follow every rule")
    total = {w: len(plan_of(settings, w)) for w in ("calibration", "final")}
    print("the real data would have", total)
    report(failures)


if __name__ == "__main__":
    if sys.argv[1:] in (["check-labels"], ["check-tables"]):
        draft = json.loads((HERE / "settings-draft.json").read_text(encoding="utf-8"))
        (check_labels if sys.argv[1] == "check-labels" else check_tables)(draft)
    elif len(sys.argv) == 3 and sys.argv[1] == "make":
        make(Path(sys.argv[2]).resolve())
    else:
        raise SystemExit(__doc__)
