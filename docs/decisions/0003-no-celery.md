# 3. Do not use Celery or Redis

Status: proposed, 1 January 2027

## Decision

Remove Celery and Redis from the original design. The `jobs` table in
[decision 2](0002-one-worker-process.md) does their work.

## Why

- We develop on Windows. The [Celery FAQ](https://docs.celeryq.dev/en/latest/faq.html) says
  Windows has not been supported since version 4, though it may still work.
- Redis would be one more service to install and keep running.
- One worker and one job at a time do not need a message queue.

## What we give up

Built-in retries, scheduling and running across several machines. We write the small part
we need: claim a job, report progress, cancel, and detect a crash.

## Change this if

We need several workers or machines. By then the app would be running on Linux.
