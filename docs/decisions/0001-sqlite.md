# 1. Use SQLite as the database

Status: built, 2 January 2027

## Decision

Store projects, runs, metrics and findings in one SQLite file, through SQLAlchemy and
Alembic. Large files stay in the `var/` folder, and the database keeps their path and hash.

## Why

- The app has one user and one worker, so a database server adds setup and no benefit.
- There is nothing to install, which helps a new laptop get running in 15 minutes.

## What we give up

SQLite allows [one writer at a time](https://sqlite.org/whentouse.html). The API and the
worker both write, so we will turn on write-ahead logging, set a busy timeout, and keep
transactions short. Never hold one open while a model trains.

## As built

Metrics and findings stay in each run's `results.json`, which never changes, and are not copied into
tables. There is no `projects` table, because the app has one user. The tables are listed in
[app/server.md](../app/server.md).

## Change this if

Several people need to write at once, or the app and database run on different machines.
Move to PostgreSQL then. SQLAlchemy makes that easier, but the migrations need re-testing.
