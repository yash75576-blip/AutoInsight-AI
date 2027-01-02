# AutoInsight AI

A web app that trains machine learning models on your spreadsheet and
explains what is wrong with the data.

Most AutoML tools stop at picking the best model. AutoInsight AI also aims
to find the root cause of statistical problems, apply a fix, and test again
to show whether the fix worked.

**Status:** the first full version works from upload to report. How often the
diagnosis is right has been [measured on simulated tables](#how-often-is-the-diagnosis-right).

## What it does

1. Upload a CSV of up to 50 MB or 200,000 rows. It describes every column and
   warns about IDs, copies and missing values. You correct the types.
2. Choose a column to predict, and say whether rows belong together or have a
   time order. It asks about any column that looks too good to be true.
3. It compares four models on rows they have not seen, and keeps a fifth of
   the rows locked for one final check.
4. For regression, it runs seven checks in order, names the problem to deal
   with first, tries fixes, and tests again.
5. It writes everything into one HTML report.

Your file never leaves your computer.

No file at hand? The home page has [three examples](docs/app/examples.md), each
with a different problem.

## How often is the diagnosis right?

We tested it once, on 15,200 simulated tables where the right answer is known. A
teammate made the tables, kept them secret until the engine was locked, and ran
the test. The rules were [fixed beforehand](docs/study-a-test-spec.md), and every
method was set to raise a false alarm on about 5% of clean tables.

This is how often each method named the right cause:

| Problem in the table | Rows | Engine | Separate tests | Combined tests |
|---|---|---|---|---|
| Curve, 6 kinds | 240 | 76–94% | 3–31% | 68–89% |
| Curve, 6 kinds | 900 | 99–100% | 6–50% | 97–100% |
| Uneven noise, 3 kinds | 240 | 52–89% | 2–84% | 54–84% |
| Uneven noise, 3 kinds | 900 | 88–99% | 1–100% | 89–99% |
| Errors linked over time, 2 kinds | 240 | 87–88% | 89% | 57–59% |
| Errors linked over time, 2 kinds | 900 | 97% | 100% | 98–99% |

Each range runs from the kind a method gets right least often to the one it gets
right most often. The other two are simpler methods that we wrote ourselves, not
published ones. *Separate tests* runs the usual checks one by one and blames the
strongest alarm. *Combined tests* checks several causes together, and corrects one
before it looks for the next.

Where the engine is weak:

- **Errors linked over time, 900 rows:** separate tests are better.
- **Noise that is bigger at both ends, 240 rows:** it is right only about half the
  time. Combined tests do about the same.
- **A sudden step, 900 rows:** in about a quarter of the tables, it also names a
  problem that is not there. That is twice as often as combined tests.
- **False alarms in the app:** the app is less strict than the test was, because it
  allows each check its own 5%. Set like that, the engine raises a false alarm on
  16–18% of the same clean tables. We worked this out after the test.
- **Real data:** the tables are simulated, with one problem at most. They do not
  show how well it works on real files.

[All the results](docs/study-a-results.md) include every answer and the code that
made the tables. Before the engine was locked, we improved it using
[separate practice tables](docs/engine/changes-after-practice.md).

## Start it

You need [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv) and
[Node.js](https://nodejs.org) 22.22 or later. On Windows, in PowerShell:

```
winget install Git.Git
winget install astral-sh.uv
winget install OpenJS.NodeJS.LTS
```

Close PowerShell and open it again. Choose a folder that OneDrive does not
copy, because it can lock the database while the app is using it. Then:

```
git clone https://github.com/yash75576-blip/AutoInsight-AI.git
cd AutoInsight-AI/frontend
npm.cmd ci
npm.cmd run build
cd ../backend
uv run python -m autoinsight
```

On Linux and Mac, write `npm` in place of `npm.cmd`. The browser opens at
http://127.0.0.1:8000 when the app is ready. That can take half a minute, and
longer the first time. Ctrl+C stops it. Next time, only the last command is
needed.

Files and results are kept in the `var` folder. To keep them somewhere else,
set the environment variable `AUTOINSIGHT_VAR` to another folder.

## Change it

Run the server and the worker in one window, and the pages in another. The
pages then reload when you save a file, at http://localhost:5173.

```
cd backend;  uv run python -m autoinsight --no-browser
cd frontend; npm.cmd run dev
```

| Check | Command |
|---|---|
| Python tests | `uv run pytest` in `backend` |
| Python style | `uv run ruff check .` in `backend` |
| Pages | `npm.cmd run lint` and `npm.cmd run build` in `frontend` |
| Whole path in a browser | `npx.cmd playwright install chromium` once, then `npm.cmd run e2e` in `frontend` |

GitHub runs all of these on every pull request.

## How it works

- The app: [server and storage](docs/app/server.md), [worker](docs/app/worker.md),
  [screens](docs/app/screens.md), [examples](docs/app/examples.md)
- The engine: [data](docs/engine/data.md), [training](docs/engine/training.md),
  [diagnostics](docs/engine/diagnostics.md), [saved runs](docs/engine/runs.md)
- [Why it is built this way](docs/decisions)

## Tech stack

Python, FastAPI, SQLite, scikit-learn, LightGBM, statsmodels, React, TypeScript

## Team

- Yash: engine, models, statistical diagnostics and app
- Yash's teammate: design and final run of Study A, its rival methods, scoring code
  and test data, and the comparison with existing platforms
