# The three examples

The home page offers three ready-made files, for people who have none at hand. All three are real public
data, and each has a different problem.

The button takes the steps a user would take: it adds the file, corrects its column types and starts a
run. Nothing is prepared, so the app says what it would say about the same file from anyone. The code is
in `backend/src/autoinsight/examples` and `api/examples.py`.

| File | Predicts | What is wrong | What the app says | The fix |
|---|---|---|---|---|
| `fish.csv` | Weight | Weight follows a curve | It names the curve first. Uneven noise is only a symptom of it | A squared term. The alarm goes away, and the error on unseen rows drops by 50% |
| `hotel-bookings.csv` | Cancelled or not | `reservation_status` gives the answer away | It asks about that column before it trains anything | Leave it out. The best ROC AUC goes from a perfect 1 to an honest 0.90 |
| `heights.csv` | Height | Line 13 has weight and height swapped | It names line 13. Uneven noise and errors that are not bell-shaped are only symptoms of it | Correct the line. Without it, no row decides the result |

## They do not show how often the app is right

These files were picked **because** the app gets them right. Many public files were tried, and these three
have a problem that is known from somewhere else, so you can judge the answer yourself. How often the app
is right on files that nobody picked is what [Study A](../study-a-test-spec.md) measures. None of these
files is part of it.

Two things were tried and left out:

- Fuel use of cars. The app finds the curve, but none of its fixes passes the second test.
- A problem over time. No public file was found where linked errors are clearly the first problem, so
  that check has no example.

## What to know about each file

**Fish.** A fish that is twice as long weighs about eight times as much. One fish, on line 42, weighs 0 g.
That is a mistake in the source, and it was left in. It happens to be among the locked rows, so the
checks never see it, but a score on the locked rows does.

The uneven noise is a close call. Once the curve is fixed, its p-value is 0.0134 (adjusted for two tests),
just above the app's limit of 0.012. With the usual 5% for each check, it would be a problem of its own.
[Why the app is stricter](../engine/diagnostics.md#how-strict-the-app-is) is explained with the engine.

**Hotel bookings.** Two columns give the answer away, and the app asks about only one of them:

| Left out | Best ROC AUC |
|---|---|
| Nothing | 1.00 |
| `reservation_status` | 0.97 |
| `reservation_status` and `reservation_status_date` | 0.90 |

The date was written down when the booking ended. If that is before the guests were due, they cancelled.
But the app checks one column at a time, and the date alone says little. So the example leaves it out
from the start, and the note on the page says so. **This is a real limit of the app**, not of the file.

`agent` and `company` are numbers that stand for companies, so the example changes them to categories.

**Heights.** The woman on line 13 is down as 166 kg and 57 cm. Asked herself, she said 56 kg and 163 cm.
The mistake is well known: [these worked examples](https://stats.oarc.ucla.edu/sas/examples/ara/applied-regression-analysis-by-john-foxchapter-11-unusual-and-influential-data/)
for a textbook by John Fox swap the two numbers back.

The example leaves out what people said about themselves. With those two columns, the app names uneven
noise first and line 13 second. One row that is far off looks like uneven noise too, and the app does not
always tell them apart.

## Where the files come from

| File | Source | Licence | Changes |
|---|---|---|---|
| `fish.csv` | P. Brofeldt (1917), fish from the lake Längelmävesi. Copied from [scikit-learn/Fish](https://huggingface.co/datasets/scikit-learn/Fish) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as that page says | None |
| `hotel-bookings.csv` | N. Antonio, A. de Almeida and L. Nunes (2019), [Hotel booking demand datasets](https://doi.org/10.1016/j.dib.2018.11.126). Copied from [vel740/hotel-booking-demand](https://huggingface.co/datasets/vel740/hotel-booking-demand) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | 2,000 of the 119,390 rows |
| `heights.csv` | C. Davis (1990), *Appetite* 15, 13–21. From the R package [carData](https://rdrr.io/cran/carData/) by J. Fox, S. Weisberg and B. Price | GPL 2 or later. The text is in `heights-licence.txt` | The column of row numbers was removed |

The 2,000 bookings were drawn once, and are in their original order. These are their rows:

```python
np.sort(np.random.default_rng(0).choice(119390, 2000, replace=False))
```

The app knows an example by its SHA-256. So `.gitattributes` tells Git not to change the ends of lines in
these files, which it otherwise does on Windows.

## Add another

1. Check that its licence lets you share it, and put it in `backend/src/autoinsight/examples`.
2. Describe it in `examples.py`. `truth` may only say what is known about the data, never what the app
   finds, because it stays on the page when the user makes other choices.
3. Add a test to `backend/tests/test_examples.py` that the app finds what the card promises.
4. If it does not, choose another file. Never change the engine to suit an example.

## Questions an interviewer might ask

- Why do these examples not prove that the app works?
- `reservation_status_date` gives the answer away too. Why does the app not ask about it, and how would
  you catch it?
- In the heights file, three checks raise an alarm. How does the app know that one row sets off all three?
