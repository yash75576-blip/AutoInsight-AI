"""Alembic runs this to apply the migrations. Store.prepare() hands it an open connection."""

from alembic import context

from autoinsight.store.models import Base

context.configure(
    connection=context.config.attributes["connection"],
    target_metadata=Base.metadata,
    render_as_batch=True,  # SQLite cannot change a column, so Alembic copies the table
)
with context.begin_transaction():
    context.run_migrations()
