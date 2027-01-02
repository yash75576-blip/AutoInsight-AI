"""The few sentences that matter most in a run, for the top of the results screen and report.

Every number comes from the saved results. Nothing is calculated here except how many rounds the
best model won.
"""

from autoinsight import names


def summarize(results: dict, test_set: dict | None) -> list[str]:
    said = [_about_models(results), _about_problems(results)]
    if test_set:
        said.append(_about_test_set(results, test_set))
    return said


def _about_models(results: dict) -> str:
    board, metric = results["leaderboard"], results["main_metric"]
    target, metric_name = results["settings"]["target"], names.METRICS[metric][0]
    best = board[0]
    if best["model"] == "baseline":
        return (
            f"No model did better than the baseline, which ignores every column. These columns "
            f"do not help to predict {target}."
        )
    baseline = next(row for row in board if row["model"] == "baseline")
    text = (
        f"{names.MODELS[best['model']]} predicts {target} best, with an average {metric_name} of "
        f"{number(best['average'][metric])}. The baseline, which ignores every column, has "
        f"{number(baseline['average'][metric])}."
    )
    second = board[1]
    if second["model"] != "baseline":
        won = sum(
            _is_better(ours[metric], theirs[metric], results["lower_is_better"])
            for ours, theirs in zip(best["folds"], second["folds"], strict=True)
        )
        text += (
            f" It beat {names.MODELS[second['model']]}, the runner-up, in {won} of "
            f"{len(best['folds'])} rounds."
        )
    return text


def _about_problems(results: dict) -> str:
    diagnosis = results["diagnosis"]
    if diagnosis is None:
        why = results["no_diagnosis"]["message"]
        return f"The data was not checked for statistical problems. {why}"
    if not diagnosis["findings"]:
        return "The checks for statistical problems found nothing that needs a fix."
    cause = next(f for f in diagnosis["findings"] if f["check"] == diagnosis["root_cause"])
    others = len(diagnosis["findings"]) - 1
    text = f"The first problem to deal with: {cause['message']}"
    if others:
        text += f" {others} more {'problem was' if others == 1 else 'problems were'} found."
    return text


def _about_test_set(results: dict, test_set: dict) -> str:
    metric = results["main_metric"]
    last = test_set["openings"][-1]
    text = (
        f"On the locked test rows, the {names.METRICS[metric][0]} of "
        f"{names.MODELS[last['model']]} is {number(last['scores'][metric])}."
    )
    times = len(test_set["openings"])
    if times > 1:
        text += f" The test set was opened {times} times, which makes this less trustworthy."
    return text


def _is_better(ours: float | None, theirs: float | None, lower: bool) -> bool:
    if ours is None or theirs is None:
        return False
    return ours < theirs if lower else ours > theirs


def number(value: float | None) -> str:
    """Four digits are enough to compare models, and easier to read."""
    if value is None:
        return "not available"
    return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.4g}"
