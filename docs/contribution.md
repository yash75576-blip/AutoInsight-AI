# Contribution statement

Status: draft for both of us to edit.

> AutoInsight AI checks a regression model in a fixed order, names the most likely root
> cause of the problems it finds, separates that cause from its side effects, applies a
> fix on training data, and tests again. We
> measure how often it names the right cause, recommends a right fix, and raises false alarms,
> using simulated data where the truth is known. We compare it with two baselines: running the
> tests one at a time, and a method based on McGuirk, Driscoll and Alwang (1993).

## How we test it

| Score | Question |
|---|---|
| Correct cause | Did it name a problem that was really planted? |
| Correct fix | Was its first recommendation one that suits that problem? |
| False alarms | How often did it report a problem in clean data? |

The three are reported separately, because a method can do well on one and badly on another.

| Baseline | What it does |
|---|---|
| Separate tests | Runs each test alone and maps each alarm to its usual fix |
| Based on the 1993 approach | Combines individual and joint tests, then changes the model and tests again |

The 1993 approach relies on a person's judgement, so our version is a set of fixed rules that we
write ourselves. We call it "based on" that approach, not the approach itself.

### Rules we agreed on 1 January 2027

1. **Same overall false-alarm rate.** A method that runs more tests raises more false alarms. We
   set each method's cut-off on separate clean data, so that all three report a problem in the
   same share of clean tables. Only then do we compare them.
2. **Rules before results.** The steps of the 1993-style method are written down and committed
   before anyone sees a score.
3. **More than one right answer.** A dataset can have several causes, and a cause can have several
   suitable fixes. Both lists are fixed when the dataset is made, not after seeing the results.
4. **A hidden final test.** Person B keeps the final data, its settings and its random seeds
   private until the engine is frozen. This repository is public, so they stay out of it. The
   engine may be tuned on practice data only.

We start with four cases: no problem, a curve, uneven noise, and errors linked over time. Until
more are added, our claims cover only those four.

## What we can say

- The first sentence describes what we plan to build. Use the present tense only once it works.
- The second sentence describes Study A. Add the numbers when they exist.

## What we should not say

- That we discovered that single tests mislead. McGuirk, Driscoll and Alwang showed this in 1993.
- That finding the source, changing the model and re-testing is a new method. Statisticians
  already do it by hand. Our part is automating it and measuring how often it is right.
- That our order of checks is new. Spanos (2018) already recommends testing the curve and
  the noise with joint tests, and testing normality last.
- That no software suggests, fits and re-tests fixes. The R package heteroTests covers this
  for uneven noise, and one of its functions tries several fixes and re-tests automatically. Our part is telling a real cause from a side
  effect, such as a missed curve that looks like uneven noise, and measuring how often our
  advice is right.
- "First" or "novel", until the reading list in [paper-notes.md](research/paper-notes.md) is done.
- That we detect all leakage. Some of it depends on facts only the user knows.
