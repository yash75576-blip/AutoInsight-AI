# Phase 0 paper notes: diagnostics and leakage

Drafted with AI help on 1 January 2027. Check each number against the paper before
quoting it anywhere. The "Read" lines say how much of each source these notes rest on.

## What these notes change

1. **"Individual tests mislead, so test in a better way" is not new.** McGuirk, Driscoll
   and Alwang showed it with simulations in 1993. We must cite them and not claim the idea.
2. **Intelligent ML Studio leaves the clearest gap.** It gives rule-based advice but does
   not measure how often its rules are right. It lists that as future work, so the gap
   may close.
3. **Neither leakage paper tests an automatic leakage detector.** Our leakage checks need
   their own measured error rates.

## The three core papers

### 1. Intelligent ML Studio (Wandhare, Parate, Tijare and Bhagat, IJCRT, 2026)

[Paper](https://ijcrt.org/fulltext.php?paper=IJCRT2611369). Read: full text, by AI summary.

**What it does.** A web platform with fixed rules for missing values, skew, correlation,
outliers and duplicates. Each finding carries evidence, an action, a risk note and a
confidence level. The test set is locked and opened once.

**Result.** Gradient boosting reached 0.840 ROC-AUC on the locked test set of one Zomato
dataset (9,551 rows, one binary target).

**What it did not test**

- How often its rules are right. Precision and recall on injected faults is future work.
- Whether its advice helps. The suggested changes were not applied and re-run.
- More than one dataset, seed or split, or any other AutoML system.
- Columns that leak by meaning. The authors removed one such column by hand.

We found no regression assumption tests, such as RESET or Breusch-Pagan, in it.

### 2. Leakage and the reproducibility crisis (Kapoor and Narayanan, Patterns, 2023)

[Paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC10499856/). Read: main text, by AI summary.
Supplement not read.

**What it does.** Collects 22 papers that report leakage, covering 17 fields and at least
294 affected papers. It sorts leakage into eight types:

| Group | Types | Can AutoInsight prevent it? |
|---|---|---|
| Train and test not separated | No test set; preprocessing on both sets; feature selection on all rows; duplicates across sets | Yes, in code |
| Features that are not legitimate | Proxies for the outcome | Only flag it and ask the user |
| Test set does not match the question | Time leakage; dependent rows across sets; sampling bias | The first two, if the user declares time or groups. Not sampling bias |

The last column is our judgement, not the paper's.

**Result.** Four of 12 civil war prediction papers had errors. Once corrected, complex
models did not perform meaningfully better than logistic regression in those four.

**What it did not test**

- Any automatic detector. Its remedy is a 21-question form that authors fill in.
- The form in real submissions. It was checked afterwards on the four flawed papers.
- Any field in depth other than civil war prediction.

### 3. Not All Data Leakage Is Equal (Sharma, arXiv, November 2026)

[Paper](https://arxiv.org/abs/2611.18598). Read: full text, by AI summary. It is a preprint.

**What it does.** Runs 600 paired comparisons: 8 datasets, 5 mistakes, 3 models, 5 splits.

| Mistake | Mean ROC-AUC inflation (points) | 95% interval |
|---|---|---|
| Target encoding before the split | 2.42 | 0.62 to 4.89 |
| Feature selection before the split | 1.93 | 0.63 to 3.39 |
| Duplicate rows in train and test | 1.52 | 0.40 to 2.80 |
| Scaling before the split | -0.01 | -0.06 to 0.03 |
| Median imputation before the split | -0.11 | -0.28 to 0.02 |

Target encoding was worse with rare categories: 5.87 points at about 2 rows per category,
against 0.61 at about 50.

**What it did not test**

- Regression, time leakage or group leakage.
- Near-duplicate rows, or columns that stand in for the target.
- Automatic detection of any of these.

## Closest work on diagnostics

"Not stated" means the pages we read do not say.

| Work | Finds | Names the cause | Applies a fix and re-tests | Error rates |
|---|---|---|---|---|
| [McGuirk, Driscoll and Alwang, 1993](https://ideas.repec.org/a/oup/ajagec/v75y1993i4p1044-1055..html) (abstract only) | Regression misspecification, with individual and joint tests | Aims to avoid wrong conclusions | Not stated | Monte Carlo study |
| [Spanos, 2018](https://econpapers.repec.org/RePEc:bla:jecsur:v:32:y:2018:i:2:p:541-577) (abstract only) | Misspecification, with joint tests | Not stated | Not stated | Not stated |
| [Autometrics examples, 2020](https://www.nuffield.ox.ac.uk/economics/Papers/2020/2020W04_RobustDiscovery.pdf) | RESET, uneven variance, autocorrelation, normality | No, the researcher interprets | Tests are used in model selection; no automatic fix described | Yes, for choosing variables |
| [gvlma](https://search.r-project.org/CRAN/refmans/gvlma/html/00gvlma.package.html) (R) | One global test and four directional tests | Partly | Not stated | Not stated |
| [rempsyc](https://cloud.r-project.org/web/packages/rempsyc/vignettes/assumptions.html) (R) | Normality, uneven variance, autocorrelation | No | No | Not stated |
| [assumphelper](https://pypi.org/project/assumphelper/0.1.6/) (Python) | RESET, Breusch-Pagan, Shapiro-Wilk, Durbin-Watson | No | No, lists usual fixes | Not stated |
| [Li and others, 2024](https://arxiv.org/abs/2411.01001) | Residual plot problems, by computer vision | No | No | Agreement with standard tests |

None of these pages describes a tool that names a cause, applies the fix, re-tests and
reports how often it was right. That is a gap in a short search, not proof that nobody
has done it.

## Still to read before claiming novelty

- [ ] McGuirk, Driscoll and Alwang in full, through the college library. **Most important.**
      Compare their testing strategy with our seven-step order.
- [ ] Spanos 2018 in full, for his joint tests.
- [ ] Papers that cite McGuirk, especially any software built on it.
