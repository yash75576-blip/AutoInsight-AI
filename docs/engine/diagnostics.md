# How the diagnostics engine works

The code is in `backend/src/autoinsight/engine`: `linear.py` and `diagnostics.py`.

```python
result = diagnose(experiment)   # regression only
result.root_cause               # the problem to deal with first
result.findings                 # real problems, each with a severity and fixes
result.symptoms                 # alarms that disappear once their cause is fixed
```

It fits an ordinary straight-line regression, the **companion model**, to the development rows.
Every result describes that model, never the random forest or LightGBM. Screens must say so.

## The main idea: cause or symptom?

One problem can set off several alarms. If the true relationship is a curve, a straight line
misses badly at the ends, so the errors there look larger. The test for uneven noise fires, even
though the noise is perfectly even.

So each later check runs twice: on the original model, and again after the earlier problem is
fixed. If the alarm disappears, it was a symptom. If it stays, it is a problem of its own.

A few extreme rows can also set off any test. If leaving them out silences an alarm, those rows
are named as the cause.

## The seven checks, in order

| Step | Question | Test | Severity is measured by | First remedy |
|---|---|---|---|---|
| 1 | Can the model be fitted? | Columns that others determine exactly | How many | Drop them |
| 2 | Is it a straight line? | Ramsey RESET, each column's square and cube, and pairs of columns multiplied | Drop in prediction error when a curve is allowed | The curve that predicts best |
| 3 | Is the noise even? | Breusch-Pagan, and White with squares only | Change in standard errors | Robust standard errors |
| 4 | Are errors linked over time? | Breusch-Godfrey, Durbin-Watson | Link between neighbouring errors | Add previous values |
| 5 | Do a few rows decide the result? | Cook's distance, outlier test | How far a coefficient moves without them | Inspect them, never delete |
| 6 | Are the errors normal? | Shapiro-Wilk | Number of rows | Bootstrap intervals |
| 7 | Do columns overlap? | VIF, condition number | How often a coefficient changes sign | Drop or combine, or Ridge |

Step 4 runs only if the user declared a time column and no two rows share a time.

## Choices worth explaining

**Severity is not the p-value.** With 20,000 rows, even a harmless difference gives a tiny
p-value. Severity asks how much the answer would change.

**Several tests, one allowance.** Steps 2 and 3 use more than one test, because each misses
something. RESET misses a U shape in one column, since a straight line through a U is flat. A square
misses an S shape, so cubes are tried too. More chances to fire would mean more false alarms, so the
tests of a check share its allowance. If 4 columns are tried one by one, the smallest p-value is also
multiplied by 4.

**Far-out values are pulled in for the curve tests.** The cube of a value 4 standard deviations out
is 64, so one row could decide the test. Values beyond 2 standard deviations are moved back to 2
before they are squared, cubed or multiplied. This lowers false alarms on lopsided columns. It
applies to RESET too, so its p-value differs a little from a textbook RESET. The fixes use the real
values.

**The shape tests allow for uneven noise.** They use robust standard errors (HC3), so uneven
noise is not mistaken for a curve.

**How a curve is chosen.** The engine tries squared terms, a spline, the logarithm of the target,
and a product of two columns. It prefers those that pass the re-test, then the one that predicts
unseen rows best.

**Some fixes cannot be re-tested.** Robust standard errors do not make the noise even. They make
the uncertainty honest while it stays uneven, so the same test would fire again. The engine says
so, and re-tests a second option, weighted least squares, instead.

**VIF for a category** covers all its yes/no columns together (generalised VIF). Otherwise the
answer would depend on which value was left out.

## What we know about its accuracy

The statistics match R on three classic datasets: Breusch-Pagan, Durbin-Watson and Shapiro-Wilk on
`cars`, VIF on `longley`, and Cook's distance on `stackloss`.

Results from our own trial data are in the pull request. **Do not quote them as the project's
results.** The same author wrote the engine and the trial data, and adjusted the engine after
seeing them. The fair test is Person B's separate simulated data, and [its results](../study-a-results.md)
are the ones to quote.

The curve check was changed after seeing results on Person B's practice data. What changed, and why,
is in [changes-after-practice.md](changes-after-practice.md).

## How strict the app is

Each check may be wrong on a small share of clean tables, and `diagnose(experiment, alpha=...)` sets
that share. Several checks run, so together they are wrong more often. With the usual 5% for each
check, the engine raises a false alarm on 16% to 18% of Study A's clean tables.

So the app uses 0.012, and raises one on about 4% to 5% of them. Study A chose that setting beforehand,
on [other clean tables](../study-a-cutoffs.md). It is `DIAGNOSIS_ALPHA` in `worker.py`. `diagnose` still
uses 5% unless it is told otherwise. The limits for VIF and Cook's distance do not depend on it.

**The published results describe the app**, for tables like the study's. Study A used 0.012 at 900 rows,
and 0.0125 at 240. So we ran its 240-row tables again with 0.012. The answer changed on 23 of 7,600, and
no score for the right cause moved by more than half a point.

**Being strict has a price.** We also ran all 15,200 tables with 5% for each check. That was after the
test, and only to see the difference. The ranges run from the lowest to the highest of the 11 kinds of
problem:

| | Rows | 5% for each check | The app |
|---|---|---|---|
| False alarm on a clean table | 240 | 18.0% | 4.7% |
| False alarm on a clean table | 900 | 15.7% | 3.7% |
| Names a wrong problem, alone or beside the right one | 240 | 11.0–24.7% | 2.7–9.7% |
| Names a wrong problem, alone or beside the right one | 900 | 12.2–40.3% | 3.2–23.7% |
| Finds nothing, though there is a problem | 240 | 2.0–28.5% | 5.7–42.5% |
| Finds nothing, though there is a problem | 900 | 0.0–6.0% | 0.0–10.7% |
| Names the right cause first | 240 | 60.2–97.3% | 51.7–93.8% |
| Names the right cause first | 900 | 87.7–100.0% | 87.8–100.0% |

On small tables, the app misses 3 to 14 more problems in every 100, depending on the kind. On larger
ones it misses hardly any more, except noise that is bigger at both ends (10.7% instead of 6.0%).

## Names used in the results

Labels for simulated data need to match these:

| Cause | Names of its fixes |
|---|---|
| `redundant_columns` | `drop_columns` |
| `shape` | `squared_terms`, `spline`, `log_target`, `interaction`, or `inspect_plot` if none could be tried |
| `spread` | `robust_standard_errors`, `weighted_least_squares`, `log_target` |
| `time` | `lagged_features` |
| `influence` | `inspect_rows` |
| `normality` | `bootstrap_intervals` |
| `collinearity` | `drop_columns`, `ridge` |

The engine names one `root_cause`, but `findings` lists every problem it believes is real. With
several planted causes, score `findings` against the whole list and `root_cause` separately.

## Questions an interviewer might ask

- A curve sets off Breusch-Pagan. Why would weighted least squares be the wrong fix?
- Why can a finding have p < 0.001 and still be low severity?
- Why does RESET miss a U shape, and why does a square miss an S shape?
- Why does overlap between columns hurt coefficients but often not predictions?
- Why are influential rows never deleted automatically?
- Your engine was tuned on your own trial data. Why is that a problem?
- The app calls a p-value of 0.03 no problem. Why not use 0.05, and what does that cost?

## Known limits

- The severity limits (for example 10% and 30%) are judgement calls.
- Missing numbers are filled with the median first, which can hide or create small patterns.
- Several extreme rows close together can hide each other.
- Only one curve type is tried at a time, so a table with two kinds may pass only partly.
- Step 4 looks only one row back, so it misses weekly or yearly patterns.
