# How the data engine works

Everything here is in `backend/src/autoinsight/engine`. It runs in four steps.

```python
dataset = load_csv("houses.csv", "var/datasets")       # loading.py
types = infer_types(dataset.table)                     # types.py
result = profile(dataset, dataset_id=1, types=types)   # profiling.py
suggest_task(dataset.table["price"], types["price"].type)  # task.py
```

If the user's file or target cannot be used, these raise `DatasetError`. It has a `code` for
the program and a `message` that can be shown to the user as it is.

## 1. `load_csv`: read the file

1. Refuse files over 50 MB, and empty files.
2. Work out the encoding, which is how bytes become letters. Try UTF-8 first, because text in
   another encoding almost never passes as valid UTF-8 by accident.
3. Work out the separator. Try comma, semicolon, tab and bar, and keep the one that splits the
   most rows into as many cells as the header.
4. Check that every row has as many cells as the header. pandas would fill short rows with
   blanks without telling anyone.
5. Fix empty and repeated column names, and remember which ones changed.
6. Save the original file and a Parquet copy, in a folder named after the file's SHA-256 hash.

**Why every cell stays as text:** a postcode such as `007` becomes `7` if it is read as a
number, and that cannot be undone. With text, the user can correct a type at any time.

## 2. `infer_types`: guess what each column holds

The first rule that fits wins, so the order matters:

| Order | Type | Rule |
|---|---|---|
| 1 | boolean | Exactly two values that form a pair, such as yes and no, or 0 and 1 |
| 2 | identifier | The name contains the word `id`, `uuid` or `guid` |
| 3 | category or identifier | Whole numbers where some start with a zero, so they are codes |
| 4 | identifier | Numbers that count up by 1 in every row, unless they look like years |
| 5 | number | At least 95% of values can be read as numbers |
| 6 | date | At least 95% of values fit one date format |
| 7 | text | Values average more than 50 characters |
| 8 | identifier | Every value is different and has no spaces, in at least 20 rows |
| 9 | category | At most 20 different values, or at most half of the values are different |
| 10 | text | Anything else |

The limits (95%, 50, 20, half) are judgement calls, not results from a paper.
On 60 public files, [94.7% of the guesses were right](column-types.md).

**Dates:** `03/04/2025` could be 3 April or 4 March. We try each format on the whole column,
because one value such as `25/04/2025` settles the order. If both orders still fit, we read the
day first and say so in the reason.

## 3. `profile`: describe the table

It returns the agreed profile JSON. Values that do not fit the type, and infinite values, count
as missing, and a warning says how many. A statistic that cannot be calculated is `null`.

**It asks about numbers that may be labels**, such as race 1, 2 or 3, or a patient number that fills
several rows. Only the user knows what a number means, so the engine asks and changes nothing.

It never looks at the target, so it is safe to run on all rows before the split.

## 4. `suggest_task`: regression or classification

- Categories and booleans: classification.
- Numbers: regression, unless there are at most 10 different whole numbers. Those may be
  labels, such as a 1 to 5 rating, so it suggests classification and says why.
- IDs, dates, free text, and columns with one value: an error that explains the problem.

## Questions an interviewer might ask

- Why read every cell as text first?
- Why check row lengths yourself when pandas can read the file?
- Why does the profile never use the target?
- When would the type guess be wrong, and what happens then?

## Known limits

- A file with no header row loses its first row to the column names.
- Names of places that mostly differ, such as 300 towns in 400 rows, are called text. The user
  can change them to a category.
- Every value must use the same date format, apart from the 5% allowance.
