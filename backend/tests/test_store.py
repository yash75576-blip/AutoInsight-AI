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
