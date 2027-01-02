# How the app is put together

The app is two Python programs and one web page.

| Part | Code | Its job |
|---|---|---|
| Server | `backend/src/autoinsight/api` | Answers the browser. Never does slow work, except reading an upload |
| Worker | `backend/src/autoinsight/worker.py` | Trains models, one job at a time. See [worker.md](worker.md) |
| Pages | `frontend/src` | Draws what the server says. See [screens.md](screens.md) |
| Storage | `backend/src/autoinsight/store` | The SQLite database and the folder of files that the two programs share |
| Examples | `backend/src/autoinsight/examples` | Three ready-made files. See [examples.md](examples.md) |
| Report | `backend/src/autoinsight/report` | Turns saved results into one HTML page |

`uv run python -m autoinsight` starts the server and the worker together. The engine has no web code
in it, so it can be tested and benchmarked without any of this.

## Follow one run

1. The browser sends a CSV to `POST /api/datasets`. The server saves it, guesses the types, writes
   the profile, and answers with a number for the dataset.
2. The user corrects types. Each change goes to `PATCH /api/datasets/1/columns`, and the new profile
   comes back.
3. The user picks a target. `POST /api/datasets/1/runs` adds a **run** and a **job** called `check`.
4. The worker finds the job and looks for leakage suspects. If there are any, the run waits for the
   user. If not, a `train` job follows at once.
5. The user answers. Columns they would not know are left out, and a `train` job is added.
6. The worker trains, diagnoses, and writes `results.json` in the run's folder.
7. The page has been asking `GET /api/runs/1` every 0.7 seconds. It sees the run is finished, and
   reads `GET /api/runs/1/results`.
8. The user opens the locked rows once. That trains a model again, so it is a third job, `open_test`.

## What is saved where

| Where | What |
|---|---|
| Table `datasets` | One row per upload, with its profile and our first guesses |
| Table `runs` | The user's choices, the suspects, their answers, and the Git commit that trained |
| Table `jobs` | The queue: what to do, how far it is, and how it ended |
| Table `worker` | One row with the time the worker last showed it was alive |
| `var/datasets/<sha256>/` | The uploaded file and its Parquet copy |
| `var/runs/<number>/` | The files in [run-format.md](../run-format.md) |

**Results are in files, not in tables.** The engine already writes them once and never changes them.
A second copy in the database could disagree with the first.

**Alembic** records each change to the tables in `store/migrations`. When the app starts, it applies
the ones your database does not have yet. So an update never asks you to delete your data.

To change a table: edit `store/models.py`, then add a file in `store/migrations/versions`. A test
fails if the two do not match.

## Choices worth explaining

**The browser sends the file as it is**, not inside a form. The server counts the bytes as they
arrive and stops at 50 MB, so a huge file never fills the disk.

**Changing a type describes one column again, not the whole table.** On the largest file this takes a
moment instead of ten seconds. A test checks that the answer equals a full new profile.

**Deleting takes the rows first, then the files.** Windows keeps a file that another program has open. The
run is then still gone from the app, and the message says which folder is left. The other way round, a
run could stay in the list with half of its results. Three more rules keep this safe:

- A run that is still working cannot be deleted, because the worker writes into its folder. The app looks
  and deletes in one transaction, and takes SQLite's write lock before it looks. So the worker cannot
  start the job in between.
- Two uploads of the same file share one folder, which goes with the last of them.
- **No number is used twice.** SQLite normally gives the number of the newest row away again once that row
  is deleted. A saved report of run 7 could then belong to a different run 7. `AUTOINCREMENT` prevents
  that. SQLite can only add it by copying the table, so that is what migration 0002 does. A test updates
  a filled older database, and compares every row before and after.

**Only this computer can use the app.** It listens on `127.0.0.1`, so there is no sign-in. That leaves
one danger: another website, open in the same browser, could send requests to it. Two rules stop that:

- Browsers add an `Origin` header that says which website a change comes from. We refuse any that is
  not this computer. They also never let another website read our answers.
- Requests must name `localhost` or `127.0.0.1` as the host. Otherwise a website could point its own
  address at this computer, and the browser would think that our answers belong to it.

**Column names are never trusted.** They come from a file, so they could hold HTML. React and Jinja
both show them as plain text, and the report is sent with a rule that blocks all scripts.

**Errors have one shape**, `{"code": ..., "message": ...}`. The message is written for the user, and
the page shows it as it is.

## Questions an interviewer might ask

- Why does training not happen inside the web request?
- Why are results in files when there is a database?
- There is no password. What stops another website from reading your data?
- Two programs write to one SQLite file. What can go wrong, and what did you do about it?
- Why does the leakage question come before training, and not with the results?
- What could go wrong if a run is deleted while the worker is busy with it?
- Why does a new run never get the number of a deleted one?

## Known limits

- It is for one person on one computer. For several people it would need sign-in and PostgreSQL.
- Each run counts its own openings of the locked rows. Two runs that predict the same column usually lock
  the same rows. So a second run, or deleting the first, allows another look that nobody counts.
- The server reads uploads itself, one at a time. A second large upload waits for the first.
- After an update has changed the tables, an older version of the app cannot open the same `var/` folder.
- Leakage is checked twice, once before the question and again inside the training run, because the
  engine's `run` always records it. On the largest file that adds 16 seconds.

## How long the largest file takes

200,000 rows and 24 columns (48 MB), measured once on a 4-core Linux machine on 2 January 2027: 10 seconds to
upload and describe, 16 to check for leakage, and 211 to train and diagnose. The server answered
every request within 0.15 seconds while the worker was busy.

On a Windows laptop (i7-13650HX) the same kind of file took 9, 20 and 90 seconds.

Starting the app took 9 seconds on that laptop, now that it
[asks Windows for full speed](worker.md#full-speed-on-windows). The first start after a break takes longer.
On Linux, loading the libraries then took 16 seconds, and under 2 seconds right after that, so most of that
wait is probably the disk. The browser opens only when the server answers.
