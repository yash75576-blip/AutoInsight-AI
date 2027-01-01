"""Decide which rows train, which rows score, and which rows stay locked until the end.

This runs before anything else looks at the target. Rows are numbered by their position in the
uploaded table, so a saved split can be reused exactly.
"""

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from sklearn.model_selection import GroupKFold, KFold, StratifiedGroupKFold, StratifiedKFold

from autoinsight.engine.errors import DatasetError

SplitKind = Literal["random", "group", "time"]
TEST_PARTS = 5  # one part in five, 20% of rows, becomes the test set


@dataclass(frozen=True)
class Split:
    kind: SplitKind
    seed: int
    test: np.ndarray  # locked row numbers
    folds: list[tuple[np.ndarray, np.ndarray]]  # (training rows, scoring rows)

    @property
    def development(self) -> np.ndarray:
        """Every row that is not locked and may be used for training."""
        return np.unique(np.concatenate([rows for fold in self.folds for rows in fold]))


def split_rows(
    rows: np.ndarray,
    target: pd.Series,
    *,
    classification: bool,
    duplicates: np.ndarray,
    groups: np.ndarray | None = None,
    times: pd.Series | None = None,
    n_folds: int = 5,
    seed: int = 0,
) -> Split:
    """Split `rows` into a locked test set and cross-validation folds.

    `target`, `duplicates`, `groups` and `times` line up with `rows`. `duplicates` gives identical
    rows the same number, so that a row can never be trained on and scored at the same time.
    Give `times` to train on the past only, or `groups` to keep each group in one piece.
    """
    if times is not None and groups is not None:
        raise ValueError("Choose a group split or a time split, not both")
    labels = target.to_numpy()
    if times is not None:
        kind: SplitKind = "time"
        development, test, folds = _time_split(times, n_folds)
    else:
        kind = "random" if groups is None else "group"
        units = duplicates if groups is None else _merge(groups, duplicates)
        parts = _cut(units, labels, classification, groups is not None, TEST_PARTS, seed)
        development, test = np.flatnonzero(parts != 0), np.flatnonzero(parts == 0)
        parts = _cut(
            units[development],
            labels[development],
            classification,
            groups is not None,
            n_folds,
            seed + 1,
        )
        folds = [
            (development[parts != number], development[parts == number])
            for number in range(n_folds)
        ]

    if classification:
        _check_classes(labels, development, folds)
    return Split(
        kind=kind,
        seed=seed,
        test=rows[test],
        folds=[(rows[train], rows[score]) for train, score in folds],
    )


def find_duplicates(table: pd.DataFrame) -> np.ndarray:
    """Give each row a number, where identical rows share the same one."""
    return table.groupby(list(table.columns), dropna=False, sort=False).ngroup().to_numpy()


def _merge(groups: np.ndarray, duplicates: np.ndarray) -> np.ndarray:
    """Join groups that share an identical row, so both rules hold together."""
    groups = pd.factorize(groups)[0]
    offset = groups.max() + 1
    size = offset + duplicates.max() + 1
    links = coo_matrix(
        (np.ones(len(groups), dtype=bool), (groups, duplicates + offset)), shape=(size, size)
    )
    return connected_components(links, directed=False)[1][groups]


def _cut(
    units: np.ndarray,
    labels: np.ndarray,
    classification: bool,
    mixed: bool,
    parts: int,
    seed: int,
) -> np.ndarray:
    """Number each row 0 to parts-1. Rows that share a unit always get the same number."""
    codes, first = np.unique(units, return_index=True)
    if len(codes) < 2 * parts:
        what = "groups" if mixed else "different rows"
        raise DatasetError(
            "too_few_rows", f"There are only {len(codes)} {what}. At least {2 * parts} are needed."
        )
    result = np.empty(len(units), dtype=int)
    if mixed:
        # A group can hold several target values, so balance them as well as the groups allow.
        splitter = StratifiedGroupKFold if classification else GroupKFold
        cuts = splitter(parts, shuffle=True, random_state=seed).split(units, labels, units)
        for number, (_, rows) in enumerate(cuts):
            result[rows] = number
        return result

    # Identical rows share a target value, so split the different rows and copy the answer back.
    unit_labels = labels[first]
    if classification:
        values, counts = np.unique(unit_labels, return_counts=True)
        if counts.min() < parts:
            rare = values[counts.argmin()]
            raise DatasetError(
                "rare_class",
                f"The target value {rare!s} appears in only {counts.min()} different rows, "
                "which is too few to train and check a model. Remove it or join it with another.",
            )
        cuts = StratifiedKFold(parts, shuffle=True, random_state=seed).split(codes, unit_labels)
    else:
        cuts = KFold(parts, shuffle=True, random_state=seed).split(codes)
    unit_parts = np.empty(len(codes), dtype=int)
    for number, (_, rows) in enumerate(cuts):
        unit_parts[rows] = number
    return unit_parts[np.searchsorted(codes, units)]


def _time_split(times: pd.Series, n_folds: int):
    """Lock the latest rows. Each fold trains on everything before the rows it scores."""
    moments = pd.factorize(times, sort=True)[0]  # 0 is the earliest, and equal times are equal
    order = np.argsort(moments, kind="stable")
    ordered = moments[order]

    def start_of(share: float) -> int:
        """Move a cut back to where that moment starts, so equal times stay together."""
        return int(np.searchsorted(ordered, ordered[int(share * len(ordered))]))

    test_start = start_of(1 - 1 / TEST_PARTS)
    share = (1 - 1 / TEST_PARTS) / (n_folds + 1)
    cuts = [start_of(share * number) for number in range(1, n_folds + 1)] + [test_start]
    if cuts[0] < 1 or min(np.diff(cuts)) < 1:
        raise DatasetError(
            "too_few_times",
            "There are too few different dates to train on the past and check on the future.",
        )
    folds = [(order[:start], order[start:end]) for start, end in zip(cuts, cuts[1:], strict=False)]
    return order[:test_start], order[test_start:], folds


def _check_classes(labels, development, folds) -> None:
    """A model cannot predict a class it has never seen."""
    wanted = set(np.unique(labels))
    for train in [development] + [train for train, _ in folds]:
        unseen = wanted - set(np.unique(labels[train]))
        if unseen:
            value = sorted(unseen, key=str)[0]
            raise DatasetError(
                "class_missing_from_training",
                f"With this split, the target value {value!s} is missing from some training rows. "
                "Use fewer folds, another kind of split, or join that value with another.",
            )
