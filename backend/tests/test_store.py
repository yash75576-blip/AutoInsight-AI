import sqlite3

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from autoinsight.store.models import Base
from autoinsight.store.store import Store


def test_the_migrations_build_exactly_the_tables_in_the_code(tmp_path):
    store = Store(tmp_path / "a folder with spaces and 100% signs")
    store.prepare()
    store.prepare()  # starting the app again changes nothing
    with store.session() as db:
        context = MigrationContext.configure(db.connection())
        assert compare_metadata(context, Base.metadata) == []
    store.close()


def test_reading_does_not_wait_for_a_writer(tmp_path):
    store = Store(tmp_path)
    store.prepare()
    with store.session() as db:
        assert db.connection().exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"
    store.close()


@pytest.fixture
def old(tmp_path, monkeypatch):
    """A database from before files could be deleted, with two files, two runs and their jobs."""
    store, upgrade = Store(tmp_path), command.upgrade
    with monkeypatch.context() as patch:
        patch.setattr(command, "upgrade", lambda config, _: upgrade(config, "0001"))
        store.prepare()
    with sqlite3.connect(tmp_path / "app.db") as database:
        database.executescript("""
            INSERT INTO datasets VALUES (1, 'a.csv', 'aa', 9, 2, 1, '{"columns": []}', '{}', 0.5);
            INSERT INTO datasets VALUES (4, 'b.csv', 'bb', 9, 2, 1, '{"columns": []}', '{}', 1.5);
            INSERT INTO runs VALUES (2, 1, '{"target": "x"}', '[]', NULL, 'abc', 2.5);
            INSERT INTO runs VALUES (7, 4, '{"target": "y"}', NULL, '{"z": true}', NULL, 3.5);
            INSERT INTO jobs VALUES (1, 2, 'check', NULL, 0, 'done', 0, 0, 0, NULL, NULL, 1, 2, 3);
            INSERT INTO jobs VALUES (3, 7, 'train', NULL, 0, 'failed', 3, 9, 1, 'a', 'b', 4, 5, 6);
        """)
    database.close()
    yield store
    store.close()


def _everything(store: Store) -> list:
    tables = ("alembic_version", "datasets", "runs", "jobs")
    with store.session() as db:
        read = db.connection().exec_driver_sql
        assert read("PRAGMA foreign_key_check").all() == []
        return [read(f"SELECT * FROM {table}").all() for table in tables]


def test_an_older_database_keeps_every_row_and_link(old):
    _, *before = _everything(old)
    old.prepare()
    version, *after = _everything(old)
    assert version != [("0001",)]
    assert after == before
    # From now on, the number of a deleted row is never used again.
    with old.writing() as db:
        change = db.connection().exec_driver_sql
        change("DELETE FROM jobs WHERE run_id = 7")
        change("DELETE FROM runs WHERE id = 7")
        change("INSERT INTO runs (dataset_id, settings, created_at) VALUES (1, '{}', 0)")
        assert change("SELECT max(id) FROM runs").scalar() == 8


def test_an_update_that_fails_changes_nothing(old, monkeypatch):
    before, upgrade = _everything(old), command.upgrade

    def fail(config, version):
        upgrade(config, version)
        raise RuntimeError("the computer was switched off")

    monkeypatch.setattr(command, "upgrade", fail)
    with pytest.raises(RuntimeError):
        old.prepare()
    assert _everything(old) == before
