# Run format

Status: in use. The app reads these files as they are described here.

This is what the engine saves after training, for the leaderboard, findings and report screens.
Two examples come from the real engine, run on made-up houses, so label them as example data on any
screen that shows them:

- [run-example.json](run-example.json) is `results.json`. It uses 3 folds to stay short. The
  default is 5.
- [test-set-example.json](test-set-example.json) is `test_set.json`.

## Files in a run's folder

| File | What it holds | When it is written |
|---|---|---|
| `folds.parquet` | For each row used: is it locked, and does it train or score in each fold | Just before the results |
| `results.json` | Everything except the test scores | Last, so a folder without it is a run that did not finish |
| `test_set.json` | Every opening of the test set, with its scores | When the user opens the test set |
| `<model>.joblib` | The model that was tested | With `test_set.json`, which holds its SHA-256 |

`results.json` never changes once written. A new run needs a new folder.

## results.json

| Key | Meaning |
|---|---|
| `dataset_sha256` | Which uploaded file was used |
| `settings` | Every choice the user made. With the same file and library versions, they give the same scores |
| `classes` | The names of the classes, in order. Empty for regression |
| `inputs` | Columns the models learned from. A date column becomes three inputs |
| `rows` | Rows for development and for the test set, and rows left out for having no target or time |
| `split` | `random`, `group` or `time` |
| `main_metric`, `lower_is_better` | What the leaderboard is ranked by, and which direction is good |
| `leaderboard` | Best model first. `spread` is the standard deviation over the folds |
| `leakage_suspects` | Suspects among the columns that were used. Empty if there are none |
| `diagnosis` | The findings. `null` if the checks could not run |
| `no_diagnosis` | If they could not run, a `code` and a `message` to show. Otherwise `null` |
| `seconds`, `versions` | How long it took, and the library versions |

Names of the checks and fixes are listed in
[engine/diagnostics.md](engine/diagnostics.md#names-used-in-the-results).

## Rules for screens

- A number that cannot be calculated is `null`. JSON has no NaN or infinity.
- Show `diagnosis.note` beside the findings. They describe a linear regression, not the best model.
- `solved` is `null` when a fix cannot be judged by the same test. Do not show that as a failure.
- A large gap between `training_average` and `average` means the model overfits.
- `rows` inside a finding are positions in the table, starting at 0. In a spreadsheet, the same row
  is usually 2 lines lower, because of the header.
- If `openings` has more than one entry, say so beside the test score, because looking twice makes
  it less trustworthy.
