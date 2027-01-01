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
- **Processes started by the fit:** on Windows, ending a process does not end the ones it
  started. Put each fit in a Windows
  [job object](https://devblogs.microsoft.com/oldnewthing/20131209-00/?p=2433), which ends
  the whole group, including when the worker dies. Test that nothing is left running.
- **Crashes:** the worker updates a heartbeat. When the worker starts, it marks any job still
  listed as running as failed, because only one worker may run at a time. Until then, the API
  shows a job with an old heartbeat as "not responding" but does not change it.
- **Half-written files:** write to a temporary name, then rename when complete.
- **Windows:** new processes start fresh there, so pass file paths and settings, not open
  connections.

## Change this if

People often wait behind each other's jobs.
