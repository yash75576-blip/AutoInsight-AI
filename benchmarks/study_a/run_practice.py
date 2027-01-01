"""Try every method on practice data. For development only, never a result.

python -m study_a.run_practice            several minutes on a laptop
python -m study_a.run_practice 1000 20    more clean tables and repeats, much slower
"""

import sys

import numpy as np

from study_a.every_method import (
    NOTES,
    answer_everything,
    count_failures,
    score_everything,
    set_cutoffs,
    start_workers,
)
from study_a.practice import DEVELOPMENT_ROWS, DEVELOPMENT_SHARE, make_practice, make_table

CALIBRATION_SEED = 2028  # practice only, like every seed in this folder


def main(calibration_tables: int = 100, repeats: int = 2) -> None:
    rng = np.random.default_rng(CALIBRATION_SEED)
    tables, labels = make_practice(repeats=repeats)
    cutoffs = {}
    with start_workers() as pool:
        for size in DEVELOPMENT_ROWS:
            total = round(size / DEVELOPMENT_SHARE)
            clean = {str(n): make_table(rng, total, "none") for n in range(calibration_tables)}
            cutoffs[size] = set_cutoffs(pool, clean)
            print(f"{size} rows: {cutoffs[size]}", flush=True)
        answers = answer_everything(pool, tables, labels, cutoffs)
    print(f"\nPRACTICE DATA. Not a result, do not quote.\n{NOTES}\n\n{count_failures(answers)}")
    for title, sheet in score_everything(answers, tables, labels).items():
        print(f"\n{title}\n{sheet.round(3).to_string(index=False)}")


if __name__ == "__main__":
    main(*map(int, sys.argv[1:]))
