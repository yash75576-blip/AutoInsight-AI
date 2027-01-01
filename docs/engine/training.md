# How the training core works

Three files in `backend/src/autoinsight/engine`: `splits.py`, `preprocessing.py` and
`training.py`.

```python
experiment = create_experiment(table, types, "price", "regression")
suspects = find_leakage_suspects(experiment)   # ask the user about these
results = cross_validate(experiment)           # leaderboard, best first
model, scores = open_test_set(experiment, "linear", default_models("regression")["linear"])
```

## 1. Split the rows first

20% of rows become the **test set** and stay locked. The rest are **development rows**, cut
into 5 folds. Each model trains on 4 folds and is scored on the fifth, five times.

| Split | Use it when | What it guarantees |
|---|---|---|
| Random | Rows are unrelated | For classification, each fold has a similar mix of classes |
| Group | One customer or shop has many rows | All rows of a group stay on one side |
| Time | You will predict the future | Training rows always come before the scored rows |

**Identical rows stay together** in every kind of split. Otherwise a model could memorise a row
and be scored on its copy. IDs and free text are ignored when comparing rows, because models
never see them. If two groups share an identical row, the groups are joined.

The time column can hold dates, or numbers such as 1, 2, 3 or a year. Numbers are used only to put
the rows in order, never as an input. Dates are also turned into inputs, as described below, because
trends and seasons can help a prediction.

**In a time split**, the first rows are only trained on and never scored, because nothing comes
before them.

## 2. One pipeline for every model

- Numbers: fill gaps with the median, add a "was missing" column, then scale.
- Categories: call gaps "(missing)", then make one column per value, 30 at most.
- Dates: turn into day count, month and day of the week.

The median, the scale and the list of categories are all learned from data. They sit inside a
scikit-learn `Pipeline`, so they are relearned from the training rows of every fold.

## 3. Compare the models

Four models: a baseline that ignores the features, a linear or logistic model, a random forest,
and LightGBM. If a model cannot beat the baseline, it has learned nothing useful.

They are ranked by RMSE for regression, ROC-AUC for two classes, and log loss for more. Each
result has an average and a spread over the folds. Scores on the training rows are kept too,
because a large gap between the two means overfitting.

## 4. Open the test set once

Picking the best of several test scores makes the winner look better than it is. So the engine
refuses a second opening unless the caller asks for it, and it records every opening.

## 5. Ask about leakage suspects

A small decision tree tries to predict the target from one column at a time. If it reaches 0.95
ROC-AUC (or R² for regression), the user is asked: "Would you know this value when you make a
prediction?" It uses development rows only. The 0.95 limit matches the default in H2O
Driverless AI. We have not yet measured how often our check is right.

## How we know it does not leak

The tests are in `tests/test_leakage.py`:

| Test | Idea |
|---|---|
| Spy | Replace a real step with one that records the rows it learns from |
| Spoiled rows | Change every hidden row to nonsense. The trained model must stay exactly the same |
| Planted leak | On noise, choosing columns before the split scores over 80%. Inside the pipeline it stays near 50% |
| Noise | All four models score about 0.5 ROC-AUC when there is nothing to learn |
| Copied rows | Random answers with every row repeated. Memorising must not help |

## Questions an interviewer might ask

- Why is scaling before the split wrong, even though it changes the score very little?
- Why does choosing features before the split matter far more?
- Why can a group split score lower than a random split on the same data, and which is right?
- Why may the test set be used only once?
- What can the leakage check never know?

## Known limits

- Group and time splits cannot be combined yet.
- Tree models cannot predict values beyond the range they trained on, which matters when a
  target grows over time.
- Cancelling is checked between model fits. Stopping within 5 seconds needs the worker to end
  the process, as described in decision record 2.
