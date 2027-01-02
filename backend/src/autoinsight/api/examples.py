"""Try the app without bringing a file."""

from fastapi import APIRouter

from autoinsight.api.datasets import AppStore, TypeChange, change_type, save_dataset
from autoinsight.api.errors import not_found
from autoinsight.api.runs import NewRun, start
from autoinsight.examples.examples import EXAMPLES, describe

router = APIRouter()


@router.get("/examples")
def list_examples() -> list[dict]:
    return [describe(slug) for slug in EXAMPLES]


@router.post("/examples/{slug}", status_code=201)
def try_example(slug: str, store: AppStore) -> dict:
    """Take the steps a user would: add the file, correct its types and start a run.

    Nothing here is special to examples, so what the app then finds is what it would find anyway.
    """
    if slug not in EXAMPLES:
        raise not_found("example")
    example = EXAMPLES[slug]
    dataset_id = save_dataset(store, example.path, example.file)["id"]
    for column, column_type in example.types.items():
        change_type(dataset_id, TypeChange(column=column, type=column_type), store)
    return start(dataset_id, NewRun(**example.choices), store)
