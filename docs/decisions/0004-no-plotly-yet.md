# 4. Draw the one chart ourselves, without Plotly

Status: built, 2 January 2027

## Decision

The plan names Plotly for charts. The MVP has one chart, the scores of each model in each round, so
`ScoreChart.tsx` draws it with about 70 lines of our own code.

## Why

- Plotly's smallest ready-made file is 1.2 MB. All our pages together, with their font, are 0.4 MB.
- The report must open without the app or the internet. It would have to carry Plotly inside it.

## What we give up

Zooming, and saving a chart as an image.

## Change this if

Phase 4 adds several chart types, such as SHAP plots and predicted against real values. Then a library
costs less than writing each one.
