# How often are column types guessed correctly?

**376 of 397 columns, or 94.7%, in 60 public CSV files. The plan asks for 95%.** With this many files,
chance alone could move the true figure to anywhere from about 92% to 97%. So this result neither
clearly meets the target nor clearly misses it.

```
cd backend
uv run python checks/column_types.py
```

It downloads the files the first time. Hugging Face limits downloads, so if it answers "Too Many
Requests", run it again later.

## How it was measured

1. **Files.** 49 came from a random draw of 50 among the 603 files with 20 or more rows and 3 to 25
   columns in `pydataset`, a collection of R datasets. Two of the 50 shared a name, so one was lost.
   The other 11 are all 8 CSV files in `vega_datasets`, and 3 from scikit-learn's Hugging Face page.
2. **Right answers.** Claude wrote down a right type for every column before running the engine on
   the files, and changed none afterwards. They are in `backend/checks/column_type_labels.csv`.
3. **Rules for the answers.** A number that stands for a group, such as race 1, 2 or 3, is a category.
   A number that names a person or place is an identifier. Ordered codes, such as a level from 1 to 4,
   may be a number or a category.
4. **Score.** Most of these files have an unnamed first column of row labels. They are nearly all easy
   to guess, so they are left out of the main figure. With them, it is 422 of 446, or 94.6%.

## Where it goes wrong

| Mistake | Columns | Example |
|---|---|---|
| An ID that repeats, and has no "id" in its name, is called a number | 7 | `subject` 1, 1, 1, 1, 2, 2 |
| A group written as a number is called a number | 6 | `race` 1, 2, 3 |
| A count that is only ever 0 or 1 is called a boolean | 4 | All in one file |
| A time that counts 1, 2, 3 is called an identifier | 2 | `time` 1 to 48 |
| A date without separators is called a number | 1 | `19750103` |
| A lab code is called text | 1 | `002-001` |

**The first two matter most.** The models then treat person 20 as twice person 10. The user can
correct the type, but nothing on the screen suggests that they should.

## What this does not show

- The author of the engine also chose the right answers. Another person might disagree on some.
- Most of these files are tidy. Files from companies or Kaggle may be messier, with more text.
- If the guesses are improved using these mistakes, this score stops being a fair test. Use new files.
