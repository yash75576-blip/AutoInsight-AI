# Study A code

Tests whether the diagnostics engine names the right cause. The rules are in
`docs/study-a-test-spec.md`.

| File | What it does |
|---|---|
| `study_a/practice.py` | Makes the public practice data and its labels |
| `study_a/separate_tests.py` | Method 2: each test alone, smallest p-value wins |
| `study_a/combined_tests.py` | Method 3: tests groups together, corrects, then tests again |
| `study_a/scoring.py` | Sets the cut-offs and scores the answers |
| `study_a/run_practice.py` | Tries the engine and methods 2 and 3 on practice data |

Still to come: the heteroTests script.

Run from this folder:

```
uv run --project ../backend python -m pytest
uv run --project ../backend python -m study_a.run_practice
```

**This repository is public.** Never put the final data, its settings, its seeds or the code that
makes it in here. Scores on practice data are for finding mistakes and must not be quoted.
