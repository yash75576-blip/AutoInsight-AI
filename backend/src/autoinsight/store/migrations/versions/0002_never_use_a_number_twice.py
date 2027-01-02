"""Never use the number of a deleted file or run again"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLES = ("datasets", "runs")


def upgrade() -> None:
    _copy_tables(autoincrement=True)


def downgrade() -> None:
    _copy_tables(autoincrement=False)


def _copy_tables(autoincrement: bool) -> None:
    """SQLite can only choose this when it makes a table, so make new ones and copy every row."""
    for table in TABLES:
        kwargs = {"sqlite_autoincrement": autoincrement}
        with op.batch_alter_table(table, recreate="always", table_kwargs=kwargs):
            pass
