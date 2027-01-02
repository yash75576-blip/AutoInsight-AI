"""Open the database and find the files. The API and the worker each make their own Store."""

import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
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
        # Two uploads of one file share a folder. Hold this while adding a file or deleting one, so
        # that a folder is never removed just as a new upload starts to rely on it.
        self.shared_folders = threading.Lock()
        self._engine = create_engine(URL.create("sqlite", database=str(self.root / "app.db")))
        event.listen(self._engine, "connect", _set_up_connection)

    def prepare(self) -> None:
        """Make the folders, and bring the tables up to date. Safe to call from two programs."""
        for folder in (self.root, self.datasets, self.uploads):
            folder.mkdir(parents=True, exist_ok=True)
        config = Config()
        config.set_main_option("script_location", "autoinsight.store:migrations")
        with FileLock(self.root / "prepare.lock"), self._engine.connect() as connection:
            config.attributes["connection"] = connection
            # SQLite changes a table by copying its rows into a new one and dropping the old one.
            # Links to the old one would look broken meanwhile, so this connection does not check
            # them. Detached, it is closed at the end, and nothing else ever uses it.
            connection.detach()
            connection.exec_driver_sql("PRAGMA foreign_keys = OFF")
            # One transaction, so a step that fails leaves the database as it was.
            connection.exec_driver_sql("BEGIN IMMEDIATE")
            command.upgrade(config, "head")
            connection.commit()

    def session(self) -> Session:
        """Use as `with store.session() as db, db.begin():`, and keep it short.

        SQLite allows one writer at a time, so never hold one open during slow work.
        """
        return Session(self._engine, expire_on_commit=False)

    @contextmanager
    def writing(self) -> Iterator[Session]:
        """A session that no other program can write beside, to look first and then change."""
        with self.session() as db, db.begin():
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
            yield db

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
