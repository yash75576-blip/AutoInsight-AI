# 2. Train models in one separate worker process

Status: built, 2 January 2027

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
- **Only one worker:** before it does anything else, the worker takes a lock on a file in `var/`
  and holds it until it exits. A second worker cannot get the lock, so it stops without touching
  any job. Use a lock held by the operating system, which is released even after a crash. Do
  not just check whether a file exists, because a crash would leave that file behind.
- **Crashes:** the worker updates a heartbeat. Once the worker holds the lock, it marks any job still
  listed as running as failed. No other worker can be alive, so this is safe. Until then, the API
  shows a job with an old heartbeat as "not responding" but does not change it.
- **Half-written files:** write to a temporary name, then rename when complete.
- **Windows:** new processes start fresh there, so pass file paths and settings, not open
  connections.

## As built

Two things are simpler than planned. How it works is in [app/worker.md](../app/worker.md).

- **One child process for each job, not for each fit.** The engine's `run` does all the fits, and ending
  the whole child is just as quick.
- **No Windows job object.** scikit-learn and LightGBM use threads here, not more processes, so there is
  only one process to end. If the worker dies, the child notices and ends itself. Tests check both on
  Linux and Windows. If a later model starts processes of its own, this needs the job object.

## Change this if

People often wait behind each other's jobs.
