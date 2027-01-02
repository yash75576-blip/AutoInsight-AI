# How runs are saved

The code is in `backend/src/autoinsight/engine/runs.py`. It joins the earlier pieces together and
writes the results to a folder.

```python
settings = RunSettings("price", "regression", types={"area": "number", "price": "number"})

# Before training: ask the user about these, and put the ones they reject in `leave_out`.
find_leakage_suspects(load_experiment(dataset.parquet_path, settings))

run(dataset.parquet_path, settings, "var/runs/1")
open_saved_test_set("var/runs/1", dataset.parquet_path, "linear")
```

`types` must list every column in the file.

## Why it is needed

The app is two programs: one answers the browser, and one trains. They cannot share Python objects,
so each step takes file paths and settings, and leaves its answer in a file.

**The lock has to be a file too.** Before this, the record of who opened the test set was only in
memory. Restarting the app would have forgotten it, and the test set could have been opened again
without anyone knowing.

## Choices worth explaining

**`results.json` is written last.** If the computer stops halfway, the file is missing, so a half
finished run can never look finished. It can be started again in the same folder.

**The split is saved, not only the seed.** A seed gives the same split only while scikit-learn cuts
rows the same way. A later version might not, and a locked row could then end up in training.

**An opening is recorded after scoring, but before anyone sees the scores.** If saving fails, no one
has seen anything, so the user keeps the one opening.

**The model file has a fingerprint (SHA-256).** Opening a `.joblib` file can run hidden code. Before
loading one, compare its SHA-256 with `test_set.json`, and never accept one from a user.

## What the app still has to do

- Create the folder's name and the database rows, and show progress.
- End the process to cancel. `should_stop` is checked only between steps, and one step can take
  minutes on a big table. After ending it, leave the folder or reuse it.
- Run one job at a time. Nothing here stops two processes from opening the same test set at once.
- Say [how strict the diagnosis is](diagnostics.md#how-strict-the-app-is), with `alpha`. Without it,
  `run` uses the engine's own 5% for each check.

## Questions an interviewer might ask

- Why is a lock kept only in memory not a real lock?
- Why save the split when you already have the seed?
- Why write the results file last?

## Known limits

- On a file of the largest size, 200,000 rows and 24 columns, a run takes about 4 minutes on a 4-core
  Linux machine and uses about 2 GB of memory. The plan allows 5 minutes. On
  a Windows laptop (i7-13650HX), one run took 4 min 14 s. More columns could pass the limit.
- Progress counts model fits only. On a file that size it stands still for about 30 seconds at the
  start, while leakage is checked, and again at the end, during the diagnosis.
- Predictions for each row are not saved, so a chart of predicted against real values is not
  possible yet.
- The Git commit is not saved. The app should record it beside the run.
