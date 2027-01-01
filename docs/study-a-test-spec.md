# Study A test spec

Status: draft by Person B, 1 January 2027, revised after Yash's reviews. Final once we both approve.

**Question:** does our engine find the right cause and the right fix more often than two simpler
methods, when all of them raise the same share of false alarms?

This file is public, so it never states the final data's settings, strengths, sizes or seeds.

## Cases and labels

| Case | `true_causes` | `acceptable_fixes` |
|---|---|---|
| No problem | none | none |
| Curve | `shape` | Those that suit the planted curve: `squared_terms`, `spline` or `interaction` |
| Uneven noise | `spread` | Not scored |
| Errors linked over time | `time` | Not scored |

Each dataset gets a label when it is made, and the label is never edited after seeing results:

```json
{"id": "p-0001", "true_causes": ["shape"], "acceptable_fixes": ["squared_terms", "spline"],
 "form": "hinge", "strength": 0.5}
```

`form` and `strength` are used for reporting only. No method ever sees a label.

**Which fixes count as right.** A fix is acceptable if it can follow more than half of the planted
curve. We measure this on a large table without noise: the share of the curve's variance, after
taking out the best straight line, that the fix explains. A test checks every label this way.

**Curves that need `log_target` are left out.** They also cause uneven noise, so they have two true
causes, and the scoring cannot handle that yet.

**Clean tables** have a straight-line relationship, even, independent and normal noise, and no
planted extreme rows. No table in any case has strongly overlapping columns (every VIF is below 5),
because that would be a second problem missing from the label. So this study does not measure how
well any method detects overlapping columns.

**No clues in the data.** Every table has the same kind of `time` column and neutral input names
(`x1`, `x2`), and file names do not reveal the case.

## What every method receives

- `time` counts the rows: 1, 2, 3 and so on. It gives the order only and is never an input.
- Our engine gets `time_column="time"` and also `leave_out={"time"}`.
- All methods use the engine's development rows, in time order. With a time column, those are the
  earliest 80%. Table sizes in the results count these rows.

## Three separate sets

| Set | Used for | Who sees it |
|---|---|---|
| Practice | Building and tuning | Both of us, may be public |
| Calibration | Clean tables only, to set each method's cut-off | Person B, until the freeze |
| Final | The result, run once | Person B, until the freeze |

For each table size, the calibration tables, the final clean tables and the final problem tables all
use the same kinds of inputs. The false-alarm rate depends on the inputs, so a cut-off only holds
for tables like the ones it was set on.

The final set may contain forms that are not in the practice set. Private files stay outside the
repository folder.

**Fingerprint.** The private settings file holds a random secret of at least 32 bytes, so that
nobody can guess the settings and check them against the fingerprint. A private list gives the
SHA-256 of the settings file, the data-making code, the library versions, and the calibration and
final tables and labels. We publish only the SHA-256 of that list. After the final run we publish
everything, so that anyone can check it.

## Methods

Each method has one cut-off, `c`. Person B writes methods 2 and 3, the heteroTests script and the
scoring code. Yash reviews them all.

**1. Our engine.** `diagnose(experiment, alpha=c)`. Its cause is `root_cause`.

**2. Separate tests.** Each test runs once, on the same straight-line model, and ignores the others.

| Cause | Test | Alarm when | Its one fix |
|---|---|---|---|
| `redundant_columns` | Columns that others determine exactly | Any are found | `drop_columns` |
| `shape` | Ramsey RESET, with the prediction squared and cubed | p < c | `squared_terms` |
| `spread` | Breusch-Pagan (Koenker's version) | p < c | `weighted_least_squares` |
| `time` | Breusch-Godfrey, one row back | p < c | `lagged_features` |
| `influence` | Largest studentised residual, with p multiplied by the number of rows; and Cook's distance | p < c, or Cook's distance above 0.5 | `inspect_rows` |
| `normality` | Shapiro-Wilk, up to 5,000 rows | p < c | `bootstrap_intervals` |
| `collinearity` | VIF | Above 10 | `drop_columns` |

If several fire, the smallest p-value is the cause. Alarms without a p-value (redundant columns,
Cook's distance, VIF) are the cause only if no p-value test fires. Ties go to the higher row.

**3. Combined tests.** Our own fixed rules, using standard individual and joint tests. Earlier work
recommends this kind of testing: McGuirk, Driscoll and Alwang (1993), and
[Spanos (2018)](https://summerseminarphilstat.com/wp-content/uploads/2019/03/spanos-2018-jes-1.pdf),
section 5.1.1. We cite both, but do not claim to reproduce either. The first version of these rules
was written before this method was coded or run on any data. One rule changed after we saw it run on
practice data, as explained below. No calibration or final data existed then.

Centre and scale each input, fit the straight-line model and keep its errors. Then:

1. **Average.** Regress the errors on the inputs, the *curve terms* (the square and cube of each
   number, and the product of each pair) and the *link term* (the previous row's error). The first
   row is dropped, because it has no previous error. Test the curve and link terms jointly. If
   p < c, test each group alone in the same regression. The smaller p-value names `shape` or `time`.
   The curve terms here are made from *pulled-in* inputs: any value beyond 2 standard deviations is
   moved back to that limit. The inputs themselves are left as they are.
2. **Correct and repeat.** Add the named group to the model, fit it again and work out its errors
   again. For a curve, add curve terms made from the real values, not the pulled-in ones. For the
   link, add the previous row's target and inputs, which drops the first row. Then do step 1 with
   the group that is left. If that fires too, name it and correct it the same way.
3. **Spread.** Regress the squared errors of the current model on the inputs and their squares, and
   test them jointly (Koenker's version). If p < c, name `spread`.
4. **Normality and extreme rows, last.** Only if step 3 is quiet, run Shapiro-Wilk and the
   studentised residual test from method 2 on the current model. By now, anything step 1 found has
   been corrected.
5. **Fixed limits.** Check redundant columns, Cook's distance and VIF on the first model, with
   method 2's limits.

The first problem named is the cause. If step 4 finds two, the smaller p-value comes first. Limits
from step 5 are the cause only if nothing else fires.

The fixes are those of method 2, except for `shape`. There, test the squares, the cubes and the
products separately, in the regression that named `shape`, so these are pulled in too. The smallest
p-value picks the fix:

| Smallest p-value | Fix |
|---|---|
| Squares | `squared_terms` |
| Cubes | `spline` |
| Products | `interaction` |

- Step 1 uses standard errors that allow for uneven noise (HC3). Otherwise uneven noise could look
  like a curve, and this method would lose unfairly.
- Products are used only when there are at least 20 rows per product. Only the products count
  towards this, because their number grows fastest. Four inputs have 6 products, so they need 120
  rows. Counting every term would need 380 rows, and the method could not see products in smaller
  tables.
- Terms that other terms determine exactly are left out, such as the square of a yes/no input.
- Ties go to the first one listed: `shape` before `time`, and squares, then cubes, then products.
- Spanos also tests for trends over time. We leave them out, because no case has one.

**Changed after the practice runs (1 January 2027).** Pulling in far-out values was added after we
saw this method run on practice data. On clean tables with 200 rows, the first joint test fired
about 9% of the time at a 5% cut-off. One reason is far-out values in lopsided columns: the cube of
a value 4 standard deviations out is 64, so one row could decide the test. Our engine made the same
change after the same practice data, recorded in `docs/engine/changes-after-practice.md`, so leaving
it out here would have been unfair to this method. The other tests did not change.

It helped only in part. On 1,654 new clean tables with 200 rows, the joint test fired 9.6% of the
time without the change and 7.7% with it. On 448 tables with 1,000 rows it was about 7% both ways.
We made no further change, because the cut-off set on the calibration tables corrects for the rest.

**Extra comparison: [heteroTests](https://cran.r-project.org/package=heteroTests) 0.17.0 (R).** It
runs its two default tests, White's and Koenker's, and names `spread` when either has p < c. It has
its own cut-off, set on the calibration tables like the others. It covers uneven noise only, so it
runs on the no problem, curve and uneven noise cases and is reported in its own table. It cannot
name a curve, and the report must say so.

## Scores

| Score | Counted as | Out of |
|---|---|---|
| Correct cause | The named cause is in `true_causes` | All tables with a problem. Finding nothing counts as wrong |
| Correct fix | The first fix for the named cause is in `acceptable_fixes` | Curve tables only. Not scored for heteroTests |
| False alarm | Any finding at all, from any check, including VIF and Cook's distance | All clean tables |

- "Correct fix" covers curves only, because the other cases have too little choice of fix for it to
  add anything to "correct cause".
- Report each case, form and table size separately, with 95% intervals, including where we lose.
  This is the main table. A second table splits each form by strength.
- Never give one combined "correct fix" score. It would depend mostly on our mix of curves.
- The report must say that method 2 only ever suggests `squared_terms` for a curve. So it cannot get
  the fix right when only `spline` or `interaction` suits, as with S-shaped curves and products.
- Also report extra findings: problems named that were not planted.
- Tables with several causes come later. Score `findings` against the whole list for those.

**Cut-offs.** For each table size, try `c` at 0.0005, 0.0010 and so on up to 0.05. Each method gets
the largest `c` that reports a problem in at most 5% of calibration tables. If a method cannot get
down to 5%, raise the shared rate for all methods at that size to the lowest rate they can all
reach. Do this before opening the final set, then check the rate on the final clean tables.

This 5% is for a whole method. The plan's 3% to 7% target is for each single check.

**If a method fails on a table.** The run continues, and the same rule holds for every method,
including heteroTests. A method fails if it stops with an error, gives a p-value that is not a
number, or, for heteroTests, swaps in another test.

- On a problem table, a failure counts as a wrong cause and a wrong fix.
- On a clean table, including a calibration table, it counts as a false alarm.
- It is never counted as an extra finding, because nothing was named.
- Report how many tables each method failed on, next to its scores.

A problem with the setup, such as R missing or the wrong version of heteroTests, is not a failed
table. It stops the run before anything is scored.

**How many.** 2,000 calibration and 1,000 final clean tables per size, and 200 per problem setting.
With 1,000 tables, a true 5% rate is measured to about ±1.4 points. With 200, an 80% score is
measured to about ±5.5 points.

## Order of work

1. Approve this spec.
2. Build and share the practice data.
3. Write, review and commit methods 2 and 3, the heteroTests script, the scoring code and the script
   for the final run, using practice data only. Put the Git tag `study-a-methods` on it. Person B's
   code does not change after this step.
4. Make the calibration and final sets, and publish the fingerprint.
5. Freeze the engine and all of Person B's code from step 3 with the Git tag `study-a-freeze`. Check
   that Person B's code is unchanged since `study-a-methods`.
6. Set the cut-offs and publish them.
7. Run the final set once, and publish everything.

The two tags let anyone check the order.

If a bug forces a change to any frozen code, fix it, make a new final set, set the cut-offs again
before running it, and report both runs.
