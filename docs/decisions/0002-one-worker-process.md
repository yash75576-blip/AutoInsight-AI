# 2. Train models in one separate worker process

Status: proposed, 1 January 2027

## Decision

The API adds a row to the `jobs` table. A second Python process picks up the row, trains,
and writes back progress. It runs one job at a time.

## Why

- Training inside a web request would tie up the API and could not be cancelled cleanly.
- One job at a time keeps memory use predictable on a laptop.

## What we must handle

- **Cancel:** the target is to stop within 5 seconds. One long model fit cannot check a
  flag, so the worker runs each fit in a child process that it can end.
- **Crashes:** the worker updates a heartbeat. A job with an old heartbeat is marked failed.
- **Half-written files:** write to a temporary name, then rename when complete.
- **Windows:** new processes start fresh there, so pass file paths and settings, not open
  connections.

## Change this if

People often wait behind each other's jobs.
