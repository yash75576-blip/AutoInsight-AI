"""Set each method's cut-off on clean tables, then score its answers against the labels."""

from collections.abc import Callable, Mapping, Sequence

import pandas as pd
from scipy.stats import binomtest

from study_a.separate_tests import Answer

CUTOFFS = tuple(round(0.0005 * step, 4) for step in range(1, 101))  # 0.0005 up to 0.05
SHARED_RATE = 0.05


def choose_cutoff(alarm_rate: Callable[[float], float], target: float) -> float | None:
    """The largest cut-off whose alarm rate is at most `target`, or None if there is none.

    A larger cut-off raises more alarms, so halving the list finds the answer in a few tries.
    """
    low, high = 0, len(CUTOFFS)  # every cut-off before `low` is fine, and none from `high` on
    while low < high:
        middle = (low + high) // 2
        if alarm_rate(CUTOFFS[middle]) <= target:
            low = middle + 1
        else:
            high = middle
    return CUTOFFS[low - 1] if low else None


def calibrate(
    alarm_rates: Mapping[str, Callable[[float], float]], target: float = SHARED_RATE
) -> tuple[float, dict[str, float]]:
    """One table size: the shared rate, and each method's cut-off.

    If a method cannot get down to the target, the rate rises for every method.
    """
    lowest = {name: rate(CUTOFFS[0]) for name, rate in alarm_rates.items()}
    shared = max(target, *lowest.values())
    return shared, {name: choose_cutoff(rate, shared) for name, rate in alarm_rates.items()}


def score(
    answers: Mapping[str, Answer],
    labels: Sequence[dict],
    sizes: Mapping[str, int],
    *,
    score_fix: bool = True,
    by_strength: bool = False,
) -> pd.DataFrame:
    """Score one method. Each row is one score, for one case, form and table size.

    Forms are never combined, because the total would depend mostly on our mix of curves.
    A failed answer names no cause or fix, so it scores as wrong, and as a false alarm if clean.
    The main table leaves `by_strength` off. The second table turns it on.
    """
    expected = [label["id"] for label in labels]
    if len(set(expected)) != len(expected):
        raise ValueError("Two labels have the same ID")
    if set(answers) != set(expected):
        raise ValueError("Every labelled table needs exactly one answer, including failures")

    marks: dict[tuple, list[bool]] = {}
    for label in labels:
        answer, truth = answers[label["id"]], label["true_causes"]
        if len(truth) > 1:
            raise ValueError("Tables with several causes are not scored yet")
        case = truth[0] if truth else "none"
        if case == "shape" and not label["form"]:
            raise ValueError("Every curve needs its form, because forms are scored separately")
        setting = (case, label["form"] or "-")
        if by_strength:
            setting += (label["strength"] or 0.0,)
        setting += (sizes[label["id"]],)
        marks.setdefault((*setting, "failed"), []).append(answer.error is not None)
        if not truth:
            marks.setdefault((*setting, "false_alarm"), []).append(answer.alarm)
            continue
        marks.setdefault((*setting, "correct_cause"), []).append(answer.cause in truth)
        extra = bool(set(answer.findings) - set(truth))
        marks.setdefault((*setting, "extra_findings"), []).append(extra)
        if score_fix and case == "shape":
            right = answer.fix in label["acceptable_fixes"]
            marks.setdefault((*setting, "correct_fix"), []).append(right)

    keys = ["case", "form", *(["strength"] if by_strength else []), "rows", "score"]
    rows = []
    for key, values in sorted(marks.items()):
        interval = binomtest(sum(values), len(values)).proportion_ci(0.95, method="wilson")
        share = sum(values) / len(values)
        rows.append((*key, share, interval.low, interval.high, len(values)))
    return pd.DataFrame(rows, columns=[*keys, "share", "low", "high", "tables"])
