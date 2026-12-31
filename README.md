# AutoInsight AI

A web app that trains machine learning models on your spreadsheet and
explains what is wrong with the data.

Most AutoML tools stop at picking the best model. AutoInsight AI also aims
to find the root cause of statistical problems, apply a fix, and test again
to show whether the fix worked.

**Status:** early development. Nothing is ready to use yet.

## Planned features

- Upload a CSV and see an automatic data profile
- Train and compare models without data leakage
- Diagnose statistical problems, fix them and re-test
- Explain predictions and download a report

## Tech stack

Python, FastAPI, scikit-learn, statsmodels, React, TypeScript

## Team

- Yash: engine, models and statistical diagnostics
- (your friend's name): app, explanations and evaluation
