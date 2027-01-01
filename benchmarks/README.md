# Study A code

Tests whether the diagnostics engine names the right cause. The rules are in
`docs/study-a-test-spec.md`.

| File | What it does |
|---|---|
| `study_a/practice.py` | Makes the public practice data and its labels |
| `study_a/separate_tests.py` | Method 2: each test alone, smallest p-value wins |
| `study_a/combined_tests.py` | Method 3: tests groups together, corrects, then tests again |
| `study_a/hetero_tests.py` and `.R` | Extra comparison: the R package heteroTests 0.17.0 |
| `study_a/scoring.py` | Sets the cut-offs and scores the answers |
| `study_a/every_method.py` | Runs every method, and scores a failure against the method that failed |
| `study_a/run_practice.py` | Tries every method on practice data |
| `study_a/final_run.py` | The final run: sets the cut-offs, then scores every method once |

The heteroTests comparison needs [R](https://cran.r-project.org/) (tried with 4.6.2). Then run this
once, with the full path to `Rscript` if your computer cannot find it:

```
Rscript install_hetero_tests.R
```

Without R, its two R tests are skipped, and `run_practice` stops with a message.

Run from this folder:

```
uv run --project ../backend python -m pytest
uv run --project ../backend python -m study_a.run_practice
```

The final run has two steps, so that the cut-offs are set before the final tables are opened. Each
folder holds one CSV per table and a `labels.json`, in the format `practice.py` writes:

```
uv run --project ../backend python -m study_a.final_run cutoffs <calibration folder> <new file>
uv run --project ../backend python -m study_a.final_run score <final folder> <that file> <new folder>
```

It never overwrites cut-offs or results.

**This repository is public.** Never put the final data, its settings, its seeds or the code that
makes it in here. Scores on practice data are for finding mistakes and must not be quoted.
