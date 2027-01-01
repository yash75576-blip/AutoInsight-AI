# Existing platforms

Status: draft by Person B, 1 January 2027, with AI help. It rests on the pages linked below, not on
using the tools. "Not stated" means those pages do not say, not that the tool cannot do it.

## What this changes for us

1. **Warnings are not new.** Several tools already flag leakage, outliers or shifted data.
2. **The closest match is not an AutoML tool.** The R package heteroTests covers uneven noise from
   test to fix to re-test, and includes simulated error rates for its tests. We must cite it, and
   it joins Study A as an extra comparison.
3. **The gap we can still test:** telling a cause from its symptoms across different problems, and
   measuring how often the named cause and first fix are right. None of these pages describes that.

## The six platforms

| Tool | Problems it detects | Explains the cause? | Re-tests after a fix? | What we can learn |
|---|---|---|---|---|
| [Intelligent ML Studio](https://ijcrt.org/fulltext.php?paper=IJCRT2611369) | Missing values, skew, correlated columns, outliers, duplicates. It does not look for leakage inside uploaded columns | No. Fixed rules give a finding, evidence, action, risk and confidence | No. The authors did not re-run with their suggested changes | Show the evidence and the rule behind every finding |
| [MLJAR AutoML](https://github.com/mljar/mljar-supervised) | Differences between groups, if the user names sensitive columns. It handles missing values. Reporting other data problems: not stated | Explains models (SHAP, importance), not data problems | Partly, for fairness only: it trains reweighted models and reports the group metrics | Its example shows accuracy falling after the fix. Report what a fix costs |
| [AutoGluon](https://auto.gluon.ai/stable/api/autogluon.tabular.TabularPredictor.fit.html) | Stacked overfitting. A separate [data exploration package](https://auto.gluon.ai/0.8.2/tutorials/eda/index.html), last released as 0.8.3 in May 2024, also covered shifted data and anomalies | Not stated | Not stated. If its stacking check is switched on, it turns stacking off when a trial run shows overfitting | Try the risky step on part of the data before trusting it |
| [H2O Driverless AI](https://docs.h2o.ai/driverless-ai/latest-stable/docs/userguide/leakage-shift-detection.html) | Possible leakage and shifted data. Its [charts](https://docs.h2o.ai/driverless-ai/latest-stable/docs/userguide/datasets-viewing.html) also flag skew, outliers and uneven spread between categories, and show missing values | Not stated. It reports the column and its score, and a file records why each column was dropped | Partly, for skew only: it suggests a transformation if the column becomes less skewed | Use two levels: warn first, drop only when almost certain |
| [DataRobot](https://docs.datarobot.com/en/reference/data-ref/data-quality-ref) | Leakage, outliers, excess zeros, disguised missing values, irregular time steps and more | Partly. It gives possible reasons for some issues, such as zeros that stand for missing values. Links between issues: not stated | Not stated. Many issues are handled automatically, and by default it builds models without the high-risk leaking columns | Say what was found, how it was handled and where to see it |
| [4Cast Lab](https://arxiv.org/abs/2610.16800) (forecasting) | Possible leakage, random splits on dated data, test inputs outside the training range, missing values, rare classes, overfitting | Not stated for data problems. It gives written reasons for its verdict on the model, and eight overfitting checks | Not stated | Measure false claims by simulation, and publish the cost |

**Numbers worth knowing**

- H2O warns when one column alone scores 0.8 or more, and drops it above 0.999. It also uses
  0.95, on the original data, for its column-by-column check. These are AUC, or R² for regression.
  Our plan quotes only the 0.95.
- DataRobot flags a column at 0.85 and removes it at 0.975, using a different score (Gini Norm).
- 4Cast Lab reports false success in 0% to 1% of random-walk simulations, against 21% to 95% for
  common reporting rules. It found a strong real signal only 36% of the time with 60 test rows.

## Found while searching

| Tool | What it does | What it does not cover |
|---|---|---|
| [heteroTests](https://cran.r-project.org/package=heteroTests) 0.17.0 (R, November 2026) | Many uneven-noise tests, plus RESET, VIF and Cook's distance. Suggests and fits remedies. Its [guide](https://cran.r-project.org/web/packages/heteroTests/vignettes/using_heteroTests.html) shows the user re-running the tests afterwards. Includes simulated error rates for its tests | Its advice always treats uneven noise as the problem. If RESET alone fires, the advice still reports limited evidence of uneven noise. One of its guides does read RESET as a missed curve and suggests splines, but the authors wrote that by hand. We found no score for how often its advice is right |
| [autovi](https://arxiv.org/abs/2606.24236) (R) | Reads residual plots by computer vision and says whether the model looks wrong | Applying a fix. It leaves finding a remedy to the user. It gives one score for the whole plot and does not name the problem |

**How heteroTests chooses a fix** (from its source code, version 0.17.0)

- The advice follows fixed rules. If White's test fires, it suggests a log or square root. If
  Breusch-Pagan or Koenker fires, it suggests weighted least squares or robust standard errors.
- The advice counts every test it is given, including RESET, as evidence of uneven noise. We ran it
  on one made-up table with a curve and even noise. Only RESET fired, and the advice said "Limited
  evidence of heteroscedasticity".
- `autoTransform` does fix and re-test automatically. It tries log, square root and Box-Cox, runs
  Breusch-Pagan on each, and keeps the one with the highest p-value.
- `autoCompareRemediations` picks between ordinary, weighted and robust regression by AIC.

So an automatic "fix, then re-test" for uneven noise already exists, and we should not claim it.

In the heteroTests guide's own example, RESET also signals a curve, but the remedy shown is
weighted least squares, and the uneven-noise tests still fire afterwards. That is the situation our
engine is meant to handle, so it would make a good demonstration.

## Still to check

- [x] Every link opens, and each row was compared with its page (by AI, 1 January 2027).
- [x] Rows checked again on fresh copies of the pages, and seven changed (by AI, 1 January 2027).
- [x] The heteroTests advice and remedy functions have been read.
- [x] Person B has checked all eight rows against their pages (2 January 2027).
- [x] The autovi paper has been read in full (by AI, 1 January 2027).
