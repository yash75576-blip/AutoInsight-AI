# MVP list

Status: frozen. Since 2 January 2027 Yash also builds the app, so the App column shows who was going to
build each part. Every row now has code: see [app/server.md](app/server.md).

**Goal:** someone who has never seen the app can upload a CSV and leave with a trustworthy
model comparison and a diagnosis of its problems. The MVP ends with Phase 3, on 7 March 2027.

## In the MVP

| # | Feature | Phase | Engine | App |
|---|---|---|---|---|
| 1 | Upload a CSV up to 50 MB or 200,000 rows, preview it, and correct column types | 1 | Yash | Person B |
| 2 | Data profile: missing values, duplicates, constant columns, likely identifiers | 1 | Yash | Person B |
| 3 | Choose a target and get a suggested task: regression or classification | 1 | Yash | Person B |
| 4 | Random, group or time-ordered splits | 2 | Yash | Person B |
| 5 | Leakage suspects, with a question to the user about each one | 2 | Yash | Person B |
| 6 | Four models per task: dummy baseline, linear or logistic, random forest, LightGBM | 2 | Yash | Person B |
| 7 | Leaderboard with average and spread across folds. The test set is opened once | 2 | Yash | Person B |
| 8 | Training progress and cancel | 2 | | Person B |
| 9 | Diagnostics for regression: ordered checks, cause, severity, fix and re-test | 3 | Yash | Person B |
| 10 | HTML report built only from saved results | 3 | | Person B |

## Not in the MVP

- **Next:** SHAP and permutation importance, XGBoost, Elastic Net, tuning, diagnostics for
  classification, batch prediction, the benchmark study, PDF reports, Docker.
- **Later:** AI assistant, Excel and Parquet upload, more models, target encoding.
- **Dropped:** live monitoring, JSON upload, PyCaret comparison.

## Rules once this is frozen

- New ideas go in a backlog file. We look at it only at the end of a phase.
- Adding a feature means removing one of similar size, and we both approve the change.

## Please confirm

The plan lists leakage suspects as part of the data profile. This list moves them to
Phase 2, because spotting a column that predicts the target too well uses the target. Our
own rule says that such checks use training rows only, so they have to come after the split.
