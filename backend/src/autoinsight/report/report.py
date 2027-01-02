"""Turn a finished run into a single HTML page that works without the app.

The page uses only what was saved: results.json, test_set.json and the run's row in the database.
"""

from datetime import UTC, datetime

from jinja2 import Environment, PackageLoader, StrictUndefined

from autoinsight import names
from autoinsight.store.models import Run
from autoinsight.summary import number, summarize

# Column names come from the user's file, so escaping is always on. A name that holds HTML is then
# shown as text. StrictUndefined turns a misspelled name into an error, not into an empty space.
_templates = Environment(
    loader=PackageLoader("autoinsight.report", "templates"),
    autoescape=True,
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


def p_value(value: float | None) -> str:
    if value is None:
        return "–"
    return "below 0.001" if value < 0.001 else f"{value:.3f}"


def severity(finding: dict) -> str:
    """How much a problem matters, in the unit that suits the check."""
    value = finding["severity_value"]
    if value is None:
        return "too large to measure"
    if finding["check"] in ("shape", "spread", "collinearity"):
        return f"{100 * value:.0f}%"
    return number(value)


def _date(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, UTC).strftime("%d %B %Y, %H:%M UTC").lstrip("0")


_templates.filters |= {
    "number": number,
    "p_value": p_value,
    "severity": severity,
    "date": _date,
    "model": names.MODELS.get,
    "metric": lambda code: names.METRICS[code][0],
    "metric_help": lambda code: names.METRICS[code][1],
    "check": lambda code: names.CHECKS[code][0],
}


def build_report(run: Run, results: dict, test_set: dict | None) -> str:
    return _templates.get_template("report.html").render(
        run=run,
        dataset=run.dataset,
        results=results,
        settings=results["settings"],
        diagnosis=results["diagnosis"],
        metrics=list(results["leaderboard"][0]["average"]),
        openings=test_set["openings"] if test_set else [],
        summary=summarize(results, test_set, run.answers),
        split_text=names.SPLITS[results["split"]],
        answers=run.answers or {},
    )
