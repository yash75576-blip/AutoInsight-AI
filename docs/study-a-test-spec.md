# Study A test spec

Status: draft by Person B, 1 January 2027. Nothing here is final until we both approve it.

**Question:** does our engine find the right cause and the right fix more often than two simpler
methods, when all of them raise the same share of false alarms?

This file is public, so it never states the final data's settings, strengths, sizes or seeds.

## Cases and labels

| Case | `true_causes` | Fixes that can be right |
|---|---|---|
| No problem | none | none |
| Curve | `shape` | Those that suit the planted curve: `squared_terms`, `spline`, `log_target` or `interaction` |
| Uneven noise | `spread` | `robust_standard_errors`, `weighted_least_squares`; `log_target` only if it suits the planted noise |
| Errors linked over time | `time` | `lagged_features` |

Each dataset gets a label when it is made, and the label is never edited after seeing results:

```json
{"id": "p-0001", "true_causes": ["shape"], "acceptable_fixes": ["squared_terms", "spline"]}
```

**No clues in the data.** Every table has a time column and neutral names (`x1`, `x2`), and file
names do not reveal the case. Otherwise a time column would give away the time case.

## Three separate sets

| Set | Used for | Who sees it |
|---|---|---|
| Practice | Building and tuning | Both of us, may be public |
| Calibration | Clean tables only, to set each method's cut-off | Person B, until the engine is frozen |
| Final | The result, run once | Person B, until the engine is frozen |

The final set may contain forms that are not in the practice set. Private files stay outside the
repository folder. Before the freeze, Person B publishes a SHA-256 fingerprint of the private
settings file, which later proves that it was not changed.

## Methods

1. **Our engine:** `diagnose(experiment, alpha=...)`.
2. **Separate tests:** each test runs alone. If several fire, the smallest p-value is the cause.
   Each cause maps to one usual fix.
3. **Based on McGuirk, Driscoll and Alwang (1993):** individual and joint tests. The exact rules go
   here, and are committed before anyone sees a score. *To do after reading the full paper.*

All methods get the same tables and the same rows. Person B writes methods 2 and 3, and Yash
reviews them, so that the engine's author does not build its competitors.

**Extra comparison: [heteroTests](https://cran.r-project.org/package=heteroTests) 0.17.0 (R).** It
covers uneven noise only, so it runs on the no problem, curve and uneven noise cases and is
reported in its own table. It names `spread` when White's or Koenker's test, its two default tests,
passes our cut-off. We score its cause and false alarms, but not its fix, because its advice is a
list without a single first choice. It cannot name a curve, and the report must say so.

## Scores

| Score | Counted as | Out of |
|---|---|---|
| Correct cause | `root_cause` is in `true_causes` | All tables with a problem. Finding nothing counts as wrong |
| Correct fix | The first fix listed for the root cause is in `acceptable_fixes` | The same tables |
| False alarm | Any finding at all, from any check | All clean tables |

- Report each case and table size separately, with 95% intervals, including where we lose.
- Also report extra findings: problems named that were not planted.
- Tables with several causes come later. Score `findings` against the whole list for those.

**Cut-offs.** For each table size, set each method's cut-off so that it reports a problem in 5% of
calibration tables. Then check that rate on the final clean tables.

**How many.** 2,000 calibration and 1,000 final clean tables per size, and 200 per problem setting.
With 1,000 tables, a true 5% rate is measured to about ±1.4 points. With 200, an 80% score is
measured to about ±5.5 points.

## Order of work

1. Approve this spec.
2. Commit the rules for both baselines and the heteroTests comparison.
3. Build and share the practice data.
4. Publish the fingerprint, then freeze the engine with a Git tag.
5. Set the cut-offs, run the final set once, and publish everything.

If a bug forces a change after step 5, fix it, make a new final set, and report both runs.

## To decide together

- [ ] Is 5% of clean tables the right shared rate? The plan's 3% to 7% target is for each check,
      not for the whole engine.
- [ ] The VIF and Cook's distance limits ignore `alpha`. What do we do if they alone exceed 5%?
- [ ] The engine always lists `robust_standard_errors` first for `spread`, and `time` has one fix.
      For those cases "correct fix" adds little to "correct cause". Is that acceptable?
