# How the worker works

The code is in `backend/src/autoinsight/worker.py`. The reasons for having it are in
[decision 2](../decisions/0002-one-worker-process.md).

## The loop

Twice a second, the worker looks in the `jobs` table for the oldest job with the status `queued`. It
marks the job as `running`, does it, and writes down how it ended.

It does not do the work itself. It starts a **child process** for each job, and the two talk through a
pipe:

```
browser -> server -> jobs table -> worker -> child process
                         ^           |  ^         |
                         +-----------+  +- pipe -+
```

The child knows only file names and settings. It sends three kinds of message: `progress`, `failed`
and `done`. Only the worker writes to the database.

## Stopping at any moment

**Cancel.** Code inside a random forest cannot look at a flag, and on a large file one forest takes half a minute. So
the worker ends the child process from outside. Each second it asks the database whether the user
wants to stop. A test checks that this takes under 5 seconds while a forest is training.

Ending a process can leave a half-written file. It does no harm here, because every file is written
under a temporary name and renamed at the end, and `results.json` comes last.

**A crash of the child**, for example when memory runs out. The pipe closes, the worker notices, and
the job is marked as failed with a message. The worker carries on.

**A crash of the worker.** Nobody would be left to end the child. So each child has a small thread that
waits for its parent to disappear, and then ends the child too. A test kills the worker and checks
that nothing is still running.

When the next worker starts, it marks any job that is still `running` as failed, and the user can press
Try again. This is safe only because there can never be two workers.

**Never two workers.** The worker first takes a lock on `var/worker.lock` and keeps it. The operating
system holds the lock, so it disappears with the process, even after a crash. Checking whether a file
exists would not work, because a crash leaves the file behind.

## Starting

The worker and the server both load the scientific libraries, which is the slow part of starting. The app
starts the worker first, so both load at the same time. The pages can still be ready a little before the
worker. A run that is started in those seconds waits in the queue, and the page says that the part that
trains models is loading. Only after 90 seconds does it say that something is wrong.

## Full speed on Windows

Windows saves power on programs that you cannot see, and on the programs that they started
([the rules](https://learn.microsoft.com/en-us/windows/win32/procthread/quality-of-service)). The black
window of the app is usually behind the browser, so that means us. On a laptop with fast and slow cores, a
hidden program can get only the slow ones.

So the app asks Windows for full speed, with `ask_for_full_speed` in `processes.py`. It asks once for
itself, and once for each process that it starts. The parent asks for the child, because the child loads
its libraries before it runs any of our code.

Measured on 2 January 2027 on a plugged-in Windows laptop (i7-13650HX), with the app started without a
window. The results were the same, and only the speed changed:

| | Before | With the request |
|---|---|---|
| The app is ready after | 37 to 38 seconds | 9 seconds |
| The fish example is finished after | 80 to 83 seconds | 17 seconds |

## Two small races

- The user cancels a waiting job at the moment the worker takes it. Both use an `UPDATE` that only
  matches while the status is still `queued`. SQLite lets one of them go first, and the other then
  changes nothing.
- The user cancels just as training finishes. If `results.json` exists, the run is finished, whatever
  the job says.

## Questions an interviewer might ask

- Why a process for each job, and not a thread?
- What happens if the power fails during training?
- How do you know that nothing keeps running after a cancel?
- Why is checking whether a lock file exists not a lock?
- Why would the same training take five times longer when you look at another window?

## Known limits

- Starting a child process loads scikit-learn again. For each job that takes about 2 seconds on Linux, and
  took 4 on the laptop above.
- Nothing limits how long a job may run. The user has to cancel it.
- A cancelled run starts again from the beginning.
