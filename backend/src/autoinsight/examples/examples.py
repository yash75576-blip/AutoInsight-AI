"""What each example is, and what is known about it.

docs/app/examples.md says where the files come from, how they were chosen, and what the app finds.
"""

from dataclasses import dataclass, field
from functools import cache
from hashlib import sha256
from pathlib import Path


@dataclass(frozen=True)
class Example:
    file: str  # in this folder, and also the name that the user sees
    title: str
    about: str
    problem: str  # in a few words, for the home page
    truth: str  # facts about the data, so this stays true whatever the user tries
    source: str
    url: str
    licence: str
    choices: dict  # what the setup page would send
    types: dict[str, str] = field(default_factory=dict)  # guesses that a user would correct

    @property
    def path(self) -> Path:
        return Path(__file__).with_name(self.file)


EXAMPLES = {
    "fish": Example(
        file="fish.csv",
        title="How much does a fish weigh?",
        about="159 fish of seven kinds from one lake in Finland, each weighed and measured.",
        problem="Weight follows a curve, not a straight line.",
        truth="A fish grows longer, higher and wider at the same time. One that is twice as long "
        "weighs about eight times as much, so a straight line cannot describe it.",
        source="Brofeldt (1917), from a copy on Hugging Face",
        url="https://huggingface.co/datasets/scikit-learn/Fish",
        licence="CC BY 4.0",
        choices={"target": "Weight", "task": "regression"},
    ),
    "hotel": Example(
        file="hotel-bookings.csv",
        title="Will a hotel booking be cancelled?",
        about="2,000 bookings at two hotels in Portugal, picked at random from 119,390.",
        problem="One column gives the answer away.",
        truth="reservation_status says how each booking ended, so nobody could know it in advance. "
        "reservation_status_date, the day that was recorded, gives part of the answer away too, "
        "but only together with other columns. The app checks one column at a time and would miss "
        "it, so this example leaves it out from the start.",
        source="Antonio, de Almeida and Nunes (2019), Data in Brief",
        url="https://doi.org/10.1016/j.dib.2018.11.126",
        licence="CC BY 4.0",
        choices={
            "target": "is_canceled",
            "task": "classification",
            "leave_out": ["reservation_status_date"],
        },
        types={"agent": "category", "company": "category"},  # numbers that stand for companies
    ),
    "heights": Example(
        file="heights.csv",
        title="How tall is someone?",
        about="200 men and women who exercise regularly. They were measured, and also asked for "
        "their weight and height.",
        problem="One row was typed in wrongly.",
        truth="Line 13 says that a woman weighs 166 kg and is 57 cm tall. She gave 56 kg and "
        "163 cm herself, so her two measurements were swapped. This example starts without what "
        "people said about themselves, so the models have to work from sex and weight.",
        source="Davis (1990), from the R package carData",
        url="https://search.r-project.org/CRAN/refmans/carData/html/Davis.html",
        licence="GPL 2 or later",
        choices={"target": "height", "task": "regression", "leave_out": ["repwt", "repht"]},
    ),
}


def describe(slug: str) -> dict:
    """What the screens show."""
    example = EXAMPLES[slug]
    shown = ("title", "about", "problem", "truth", "source", "url", "licence")
    return {"slug": slug} | {name: getattr(example, name) for name in shown}


def recognise(fingerprint: str) -> dict | None:
    """Describe the example with this SHA-256, if the file is one of ours."""
    slug = _fingerprints().get(fingerprint)
    return describe(slug) if slug else None


@cache
def _fingerprints() -> dict[str, str]:
    return {sha256(one.path.read_bytes()).hexdigest(): slug for slug, one in EXAMPLES.items()}
