# Contribution statement

Status: draft for both of us to edit.

> AutoInsight AI checks a regression model in a fixed order, names the most likely root
> cause of the problems it finds, applies a fix on training data, and tests again. We
> measure how often its first recommendation is right on simulated data with known
> problems, and compare it with running the same tests independently.

## What we can say

- The first sentence describes what we plan to build. Use the present tense only once it works.
- The second sentence describes Study A. Add the numbers when they exist.

## What we should not say

- That we discovered that single tests mislead. McGuirk, Driscoll and Alwang showed this in 1993.
- That finding the source, changing the model and re-testing is a new method. Statisticians
  already do it by hand. Our part is automating it and measuring how often it is right.
- "First" or "novel", until the reading list in [paper-notes.md](research/paper-notes.md) is done.
- That we detect all leakage. Some of it depends on facts only the user knows.
