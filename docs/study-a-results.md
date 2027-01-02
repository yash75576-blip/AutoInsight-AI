# Study A results

Does the engine name the right cause of a problem more often than simpler methods do? This page
gives the answer on simulated tables, including where the engine loses. The rules were fixed
beforehand in [the test spec](study-a-test-spec.md).

- **Curves:** the engine names the right cause far more often than separate tests. It also beats
  combined tests at 240 rows. At 900 rows, those two are about equal.
- **Errors linked over time:** at 240 rows, the engine and separate tests are about equal, and both
  are far ahead of combined tests. At 900 rows, separate tests are best.
- **Uneven noise:** the engine and combined tests are close. Both miss about half of the tables that
  are noisier at both ends, at 240 rows.

Every number below is a percentage of tables, with its 95% interval in brackets. "Rows" counts the
rows the methods see. There are 200 tables for each problem, strength and size, so each number in
the problem tables is from 600 tables. We give no single overall score, because it would depend on
our mix of problems.

## Right cause

| Problem | Rows | Engine | Separate tests | Combined tests |
|---|---|---|---|---|
| Different slope in two groups | 240 | 93.2 (90.9–94.9) | 13.5 (11.0–16.5) | 85.5 (82.5–88.1) |
| Different slope in two groups | 900 | 100.0 (99.4–100.0) | 28.8 (25.4–32.6) | 100.0 (99.4–100.0) |
| Late bend | 240 | 93.0 (90.7–94.8) | 9.8 (7.7–12.5) | 84.7 (81.6–87.3) |
| Late bend | 900 | 100.0 (99.4–100.0) | 18.5 (15.6–21.8) | 100.0 (99.4–100.0) |
| Product of two columns | 240 | 92.3 (89.9–94.2) | 30.5 (26.9–34.3) | 83.5 (80.3–86.3) |
| Product of two columns | 900 | 100.0 (99.4–100.0) | 50.0 (46.0–54.0) | 100.0 (99.4–100.0) |
| Sudden step | 240 | 76.0 (72.4–79.2) | 6.2 (4.5–8.4) | 68.0 (64.2–71.6) |
| Sudden step | 900 | 99.2 (98.1–99.6) | 16.5 (13.7–19.7) | 96.8 (95.1–98.0) |
| U shape | 240 | 90.2 (87.5–92.3) | 28.5 (25.0–32.2) | 80.5 (77.1–83.5) |
| U shape | 900 | 100.0 (99.4–100.0) | 35.5 (31.8–39.4) | 100.0 (99.4–100.0) |
| Wave | 240 | 94.2 (92.0–95.8) | 2.7 (1.6–4.3) | 88.8 (86.1–91.1) |
| Wave | 900 | 100.0 (99.4–100.0) | 5.5 (3.9–7.6) | 100.0 (99.4–100.0) |
| Noisier at both ends | 240 | 51.7 (47.7–55.6) | 2.3 (1.4–3.9) | 53.5 (49.5–57.5) |
| Noisier at both ends | 900 | 87.8 (85.0–90.2) | 1.2 (0.6–2.4) | 89.0 (86.2–91.3) |
| Noise grows steadily | 240 | 85.0 (81.9–87.6) | 78.2 (74.7–81.3) | 79.7 (76.3–82.7) |
| Noise grows steadily | 900 | 98.8 (97.6–99.4) | 100.0 (99.4–100.0) | 98.8 (97.6–99.4) |
| One group noisier | 240 | 89.2 (86.4–91.4) | 84.2 (81.0–86.9) | 84.2 (81.0–86.9) |
| One group noisier | 900 | 98.8 (97.6–99.4) | 99.8 (99.1–100.0) | 98.2 (96.7–99.0) |
| Errors fade over many rows | 240 | 87.7 (84.8–90.1) | 89.0 (86.2–91.3) | 57.3 (53.3–61.2) |
| Errors fade over many rows | 900 | 96.7 (94.9–97.8) | 100.0 (99.4–100.0) | 97.8 (96.3–98.7) |
| Errors linked to the next row | 240 | 87.0 (84.1–89.5) | 89.0 (86.2–91.3) | 59.0 (55.0–62.9) |
| Errors linked to the next row | 900 | 97.0 (95.3–98.1) | 100.0 (99.4–100.0) | 99.0 (97.8–99.5) |

## Right fix for a curve

| Problem | Rows | Engine | Separate tests | Combined tests |
|---|---|---|---|---|
| Different slope in two groups | 240 | 93.0 (90.7–94.8) | 0.0 (0.0–0.6) | 85.0 (81.9–87.6) |
| Different slope in two groups | 900 | 100.0 (99.4–100.0) | 0.0 (0.0–0.6) | 100.0 (99.4–100.0) |
| Late bend | 240 | 92.8 (90.5–94.6) | 9.8 (7.7–12.5) | 84.5 (81.4–87.2) |
| Late bend | 900 | 100.0 (99.4–100.0) | 18.5 (15.6–21.8) | 100.0 (99.4–100.0) |
| Product of two columns | 240 | 92.3 (89.9–94.2) | 0.0 (0.0–0.6) | 83.0 (79.8–85.8) |
| Product of two columns | 900 | 100.0 (99.4–100.0) | 0.0 (0.0–0.6) | 100.0 (99.4–100.0) |
| Sudden step | 240 | 75.0 (71.4–78.3) | 0.0 (0.0–0.6) | 67.2 (63.3–70.8) |
| Sudden step | 900 | 99.2 (98.1–99.6) | 0.0 (0.0–0.6) | 96.8 (95.1–98.0) |
| U shape | 240 | 89.5 (86.8–91.7) | 28.5 (25.0–32.2) | 79.5 (76.1–82.5) |
| U shape | 900 | 100.0 (99.4–100.0) | 35.5 (31.8–39.4) | 100.0 (99.4–100.0) |
| Wave | 240 | 93.8 (91.6–95.5) | 0.0 (0.0–0.6) | 88.5 (85.7–90.8) |
| Wave | 900 | 100.0 (99.4–100.0) | 0.0 (0.0–0.6) | 100.0 (99.4–100.0) |

Separate tests only ever suggest squared terms for a curve. So they cannot get the fix right where
only a spline or an interaction suits, and score 0 there by design.

## False alarms on clean tables

Each number is from 1,000 tables. The cut-offs aimed for 5%.

| Rows | Engine | Separate tests | Combined tests | heteroTests |
|---|---|---|---|---|
| 240 | 4.7 (3.6–6.2) | 5.4 (4.2–7.0) | 5.0 (3.8–6.5) | 6.6 (5.2–8.3) |
| 900 | 3.7 (2.7–5.1) | 4.7 (3.6–6.2) | 5.3 (4.1–6.9) | 3.8 (2.8–5.2) |

The heteroTests rate at 240 rows is above 5%, and its interval leaves 5% out.

## Problems named that were not there

| Problem | Rows | Engine | Separate tests | Combined tests |
|---|---|---|---|---|
| Different slope in two groups | 240 | 5.0 (3.5–7.0) | 11.7 (9.3–14.5) | 3.7 (2.4–5.5) |
| Different slope in two groups | 900 | 4.5 (3.1–6.5) | 40.2 (36.3–44.1) | 5.3 (3.8–7.4) |
| Late bend | 240 | 2.8 (1.8–4.5) | 26.0 (22.7–29.7) | 1.8 (1.0–3.3) |
| Late bend | 900 | 3.2 (2.0–4.9) | 53.8 (49.8–57.8) | 3.7 (2.4–5.5) |
| Product of two columns | 240 | 4.8 (3.4–6.9) | 35.8 (32.1–39.7) | 6.5 (4.8–8.8) |
| Product of two columns | 900 | 4.3 (3.0–6.3) | 67.5 (63.7–71.1) | 5.2 (3.7–7.2) |
| Sudden step | 240 | 6.0 (4.4–8.2) | 3.7 (2.4–5.5) | 3.8 (2.6–5.7) |
| Sudden step | 900 | 23.7 (20.4–27.2) | 6.5 (4.8–8.8) | 11.5 (9.2–14.3) |
| U shape | 240 | 5.0 (3.5–7.0) | 49.3 (45.3–53.3) | 8.8 (6.8–11.4) |
| U shape | 900 | 4.0 (2.7–5.9) | 67.2 (63.3–70.8) | 3.8 (2.6–5.7) |
| Wave | 240 | 2.8 (1.8–4.5) | 3.5 (2.3–5.3) | 3.3 (2.2–5.1) |
| Wave | 900 | 3.3 (2.2–5.1) | 8.7 (6.7–11.2) | 4.2 (2.8–6.1) |
| Noisier at both ends | 240 | 10.2 (8.0–12.8) | 28.8 (25.4–32.6) | 5.8 (4.2–8.0) |
| Noisier at both ends | 900 | 9.7 (7.6–12.3) | 51.7 (47.7–55.6) | 2.8 (1.8–4.5) |
| Noise grows steadily | 240 | 9.5 (7.4–12.1) | 53.0 (49.0–57.0) | 3.8 (2.6–5.7) |
| Noise grows steadily | 900 | 6.3 (4.6–8.6) | 77.5 (74.0–80.7) | 1.2 (0.6–2.4) |
| One group noisier | 240 | 9.0 (7.0–11.6) | 58.2 (54.2–62.0) | 4.5 (3.1–6.5) |
| One group noisier | 900 | 5.3 (3.8–7.4) | 77.5 (74.0–80.7) | 1.8 (1.0–3.3) |
| Errors fade over many rows | 240 | 4.0 (2.7–5.9) | 4.3 (3.0–6.3) | 4.5 (3.1–6.5) |
| Errors fade over many rows | 900 | 5.5 (3.9–7.6) | 5.7 (4.1–7.8) | 6.0 (4.4–8.2) |
| Errors linked to the next row | 240 | 4.5 (3.1–6.5) | 4.7 (3.2–6.7) | 5.0 (3.5–7.0) |
| Errors linked to the next row | 900 | 4.5 (3.1–6.5) | 4.2 (2.8–6.1) | 5.2 (3.7–7.2) |

## heteroTests

The R package heteroTests only looks for uneven noise, so it is kept apart. The first six rows are
tables that do have uneven noise. The rest have only a curve, so there the answer is wrong.

| Problem | Rows | heteroTests reports uneven noise |
|---|---|---|
| Noisier at both ends | 240 | 62.0 (58.1–65.8) |
| Noisier at both ends | 900 | 89.8 (87.2–92.0) |
| Noise grows steadily | 240 | 94.5 (92.4–96.1) |
| Noise grows steadily | 900 | 100.0 (99.4–100.0) |
| One group noisier | 240 | 96.0 (94.1–97.3) |
| One group noisier | 900 | 100.0 (99.4–100.0) |
| Different slope in two groups | 240 | 58.7 (54.7–62.5) |
| Different slope in two groups | 900 | 75.2 (71.6–78.5) |
| Late bend | 240 | 37.5 (33.7–41.4) |
| Late bend | 900 | 63.5 (59.6–67.3) |
| Product of two columns | 240 | 68.0 (64.2–71.6) |
| Product of two columns | 900 | 81.5 (78.2–84.4) |
| Sudden step | 240 | 8.0 (6.1–10.4) |
| Sudden step | 900 | 5.8 (4.2–8.0) |
| U shape | 240 | 74.5 (70.9–77.8) |
| U shape | 900 | 90.2 (87.5–92.3) |
| Wave | 240 | 7.2 (5.4–9.5) |
| Wave | 900 | 15.5 (12.8–18.6) |

## Where the engine loses or is weak

- **Errors linked over time, 900 rows.** Separate tests find nearly all of them. The engine misses
  about 3 in 100, because it blames a curve or uneven noise instead.
- **Noisier at both ends, 240 rows.** The engine is right about half the time. When it is wrong, it
  usually reports nothing.
- **Sudden step, 900 rows.** The engine nearly always names the curve, but in about a quarter of the
  tables it also names a problem that is not there, mostly uneven noise. This happens about twice as
  often as with combined tests.
- **Extra findings with uneven noise.** The engine names more problems that are not there than
  combined tests do, at both sizes.
- **Uneven noise, 240 rows.** heteroTests finds it more often than the engine does. The cost is that
  it also reports uneven noise in many tables that only have a curve.

## Limits

- The tables are simulated. These results do not show how well the engine works on real data.
- Each table has one problem at most. Tables with several problems were not tested.
- We chose the kinds of problem and their strengths, and other choices would give other numbers.
  [by_strength.csv](study-a-results/by_strength.csv) splits every score by strength.
- Members of this project wrote the two simpler methods, before any result existed.
- AI helped write the code, choose the settings and write this page. Person B approved the settings
  before the data was made.

## How it was run

1. The study code was fixed at the tag `study-a-methods`, and had not changed at `study-a-freeze`.
2. The data was made once, and [its fingerprint](study-a-fingerprint.md) published.
3. The engine was frozen at `study-a-freeze` (`47d8681`).
4. [The cut-offs](study-a-cutoffs.md) were set and published.
5. The final run was done once, on 2 January 2027, with the frozen code. It was not restarted. No
   method failed on any of the 15,200 tables.

Both runs used one processor thread per worker (`OMP_NUM_THREADS=1` and `OPENBLAS_NUM_THREADS=1`).

## Check it yourself

Everything is in [study-a-results](study-a-results):

| File | What it holds |
|---|---|
| `answers.csv` | Every method's answer to every table |
| `main.csv`, `by_strength.csv` | The scores, and the scores split by strength |
| `hetero_main.csv`, `hetero_by_strength.csv` | The same for heteroTests |
| `notes.txt` | The notes and failure counts that the final run printed |
| `settings.json`, `make_data.py` | The settings with the random secret, and the code that made the data |
| `private-list.json` | The list behind the fingerprint. It is no longer private |
| `final-labels.json`, `calibration-labels.json` | The right answer for every table |
| `remake.py` | Makes every table again and compares it with the list |

The tables take about 1.5 GB, so they are not in the repository. To make them again, run this in
`docs/study-a-results`:

```
uv run --project ../../backend python remake.py <new folder>
```

On the computer that made the data, all 19,204 files came out exactly the same. Use the library
versions in `private-list.json`, because others can change the last digits.
