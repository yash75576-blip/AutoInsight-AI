"""Open the database and find the files. The API and the worker each make their own Store."""

import os
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from filelock import FileLock
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session

from autoinsight.store.models import Dataset, Run, Worker

WORKER_SILENT_AFTER = 10  # seconds without a sign of life


def default_root() -> Path:
    """`var/` in the repository, unless AUTOINSIGHT_VAR names another folder."""
    chosen = os.environ.get("AUTOINSIGHT_VAR")
    return Path(chosen) if chosen else Path(__file__).parents[4] / "var"


class Store:
    def __init__(self, root: Path | str):
        self.root = Path(root).resolve()
        self.datasets = self.root / "datasets"
        self.uploads = self.root / "uploads"  # half-received files
        self._engine = create_engine(URL.create("sqlite", database=str(self.root / "app.db")))
        event.listen(self._engine, "connect", _set_up_connection)

    def prepare(self) -> None:
        """Make the folders, and bring the tables up to date. Safe to call from two programs."""
        for folder in (self.root, self.datasets, self.uploads):
            folder.mkdir(parents=True, exist_ok=True)
        config = Config()
        config.set_main_option("script_location", "autoinsight.store:migrations")
        with FileLock(self.root / "prepare.lock"), self._engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")

    def session(self) -> Session:
        """Use as `with store.session() as db, db.begin():`, and keep it short.

        SQLite allows one writer at a time, so never hold one open during slow work.
        """
        return Session(self._engine, expire_on_commit=False)

    def close(self) -> None:
        self._engine.dispose()

    def parquet(self, dataset: Dataset) -> Path:
        return self.datasets / dataset.sha256 / "data.parquet"

    def run_folder(self, run: Run) -> Path:
        return self.root / "runs" / str(run.id)

    def worker_is_alive(self, db: Session) -> bool:
        worker = db.get(Worker, 1)
        return worker is not None and time.time() - worker.seen_at < WORKER_SILENT_AFTER


def _set_up_connection(connection, _) -> None:
    cursor = connection.cursor()
    cursor.execute("PRAGMA journal_mode = WAL")  # reading does not block writing
    cursor.execute("PRAGMA busy_timeout = 5000")  # wait for the other program, do not fail
    cursor.execute("PRAGMA foreign_keys = ON")
    cursor.close()
