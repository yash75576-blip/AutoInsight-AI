# How the screens work

The code is in `frontend/src`. It is React with TypeScript, and Tailwind for the styling.

| File | What it holds |
|---|---|
| `api.ts` | Every request to the server, and the type of every answer |
| `App.tsx` | Which page belongs to which address |
| `pages/HomePage.tsx` | Upload, the list of files and runs, and the [examples](examples.md) |
| `pages/DatasetPage.tsx` | Warnings, column types and the first rows |
| `pages/SetupPage.tsx` | Target, task, split, and columns to leave out. Can start from an earlier run |
| `pages/RunPage.tsx` | Progress, the leakage questions, and what to do after a stop |
| `pages/Results.tsx` | Leaderboard, the locked rows, findings |
| `components/` | The pieces that pages share |

## Ideas that explain most of the code

**The server decides, the page shows.** A run has one `state`: `working`, `questions`, `finished` or
`stopped`. `RunPage` picks what to draw from that one word. There is no second copy of the logic in
the browser.

**React Query keeps the answers.** `useQuery` fetches something and remembers it under a key such as
`['dataset', '1']`. When the user changes a type, the new profile replaces the remembered one, and
every part of the page that uses it redraws.

**Progress is polling.** While a job is active, the page asks again every 0.7 seconds, and then stops.
A push connection would save a few requests and add a second way for things to break.

**An earlier run fills in the setup page.** "Make other choices" opens it with the number of the run, as
in `/datasets/1/setup?from=7`. The page asks the server for run 7 and starts with its choices. Columns that
were left out because of a leakage question are then left out too. If run 7 is gone, the page is empty.

**Names come from the server.** `backend/src/autoinsight/names.py` holds the plain name of every model,
metric and check, and `summary.py` writes the sentences at the top. The report uses the same two
files, so the screen and the report cannot say different things.

**One chart, drawn by hand.** See [decision 4](../decisions/0004-no-plotly-yet.md).

## What the screens do for honesty

- The setup page asks how rows belong together, because only the user knows.
- Each leakage suspect is a question that must be answered. There is no default.
- The leaderboard shows every round, not only the average, so a lucky win is visible.
- The locked rows need a choice of model first. A second look needs a button that says "anyway", and
  both the screen and the report then say how often they were opened.
- Findings always carry the note that they describe a linear regression, not the best model.
- A fix that the test cannot judge says so. It is not shown as a failure.
- An example says what is known about its data, so the user can see whether the app is right.
- Deleting asks first, and says what goes and what stays.

## Tests

`e2e/full-path.spec.ts` starts the real app and clicks through it in a browser: one file from upload to
report, one bad file, one cancelled run, and one example that is deleted again.

## Questions an interviewer might ask

- What does React Query do that `useEffect` with `fetch` does not?
- Why does the page not calculate the best model itself?
- What would you change if training took hours and not minutes?
