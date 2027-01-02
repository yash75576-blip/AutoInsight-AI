"""The database tables. Every time is in seconds since 1970, in UTC.

Results are not in here. They are in each run's folder, in the files that docs/run-format.md
describes, so the screens and the report read the same numbers.
"""

import time

from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# Without this, SQLite gives the number of the newest row away again once that row is deleted. A
# saved report, a bookmark or a folder of results could then belong to two different runs.
NEVER_REUSE_NUMBERS = {"sqlite_autoincrement": True}

DELETE_TOGETHER = "all, delete-orphan"  # a file takes its runs with it, and a run takes its jobs


class Base(DeclarativeBase):
    type_annotation_map = {dict: JSON, list: JSON}


class Dataset(Base):
    """One upload. Uploading the same file twice gives two rows that share one folder."""

    __tablename__ = "datasets"
    __table_args__ = NEVER_REUSE_NUMBERS

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str]
    sha256: Mapped[str]
    size_bytes: Mapped[int]
    n_rows: Mapped[int]
    n_columns: Mapped[int]
    # A wide file has a long profile, so it is only read when a screen asks for it.
    profile: Mapped[dict] = mapped_column(deferred=True)  # holds the user's column types
    guesses: Mapped[dict] = mapped_column(deferred=True)  # column -> the type we guessed, and why
    uploaded_at: Mapped[float] = mapped_column(default=time.time)

    runs: Mapped[list["Run"]] = relationship(
        back_populates="dataset", order_by="Run.id.desc()", cascade=DELETE_TOGETHER
    )


class Run(Base):
    """One question about one dataset: this target, with these choices."""

    __tablename__ = "runs"
    __table_args__ = NEVER_REUSE_NUMBERS

    id: Mapped[int] = mapped_column(primary_key=True)
    dataset_id: Mapped[int] = mapped_column(ForeignKey("datasets.id"), index=True)
    settings: Mapped[dict]  # the engine's RunSettings
    suspects: Mapped[list | None]  # columns that may leak the answer; None until checked
    answers: Mapped[dict | None]  # suspect -> would the user know it when predicting?
    code_version: Mapped[str | None]  # the Git commit that trained the models
    created_at: Mapped[float] = mapped_column(default=time.time)

    dataset: Mapped[Dataset] = relationship(back_populates="runs")
    jobs: Mapped[list["Job"]] = relationship(
        back_populates="run", order_by="Job.id", cascade=DELETE_TOGETHER
    )


class Job(Base):
    """A piece of slow work for the worker. This table is the queue: the lowest id goes first."""

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), index=True)
    kind: Mapped[str]  # check, train or open_test
    model: Mapped[str | None]  # only for open_test
    again: Mapped[bool] = mapped_column(default=False)  # the user agreed to a second opening
    status: Mapped[str] = mapped_column(default="queued", index=True)
    done: Mapped[int] = mapped_column(default=0)  # model fits finished
    total: Mapped[int] = mapped_column(default=0)
    cancel_requested: Mapped[bool] = mapped_column(default=False)
    error_code: Mapped[str | None]
    error_message: Mapped[str | None]
    created_at: Mapped[float] = mapped_column(default=time.time)
    started_at: Mapped[float | None]
    finished_at: Mapped[float | None]

    run: Mapped[Run] = relationship(back_populates="jobs")


class Worker(Base):
    """A single row that the worker updates every second or so, to show that it is alive."""

    __tablename__ = "worker"

    id: Mapped[int] = mapped_column(primary_key=True)
    seen_at: Mapped[float]
