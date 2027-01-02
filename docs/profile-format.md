# Profile format

Status: in use. The app adds one key to each column, `guessed_type`, which is our first guess. `type`
is the user's choice once they change it.

[profile-example.json](profile-example.json) shows what the engine returns after reading a
file. The values are made up, so label them as example data on any screen that shows them.

## Rules

- Every column has the same keys. A key that does not apply is `null`, never left out.
- `type` is one of `number`, `category`, `boolean`, `date`, `text` or `identifier`.
- `missing_percent` runs from 0 to 100, not 0 to 1.
- `unique` does not count missing values.
- `stats` is only for `number`. `date_range` is only for `date`.
- `top_values` is only for `category` and `boolean`. It holds at most 10 values, most common
  first, and each `value` is text.
- A number that cannot be calculated is `null`. JSON has no NaN or infinity.
- `duplicate_rows` counts the extra copies. Three identical rows count as 2.

## Warnings

Each warning has a `code` for the program, and a `message` to show the user.
`column` is `null` when the warning is about the whole file.

| Code | Shown when |
|---|---|
| `likely_identifier` | The column looks like an ID |
| `constant_column` | Every value is the same |
| `high_missing` | More than 20% of values are missing. This limit is a starting guess |
| `duplicate_rows` | The file has at least one duplicate row |
| `renamed_column` | The column name was empty or repeated, so we changed it |
| `unreadable_values` | Some values do not fit the column type, so they count as missing |
| `possible_code` | The column is a number, but may stand for groups or be an ID. Ask the user, and let them change the type |
| `infinite_values` | Some values are infinite, so they count as missing |

## Changed from the draft in Person B's guide

- Added `date_range`, because the guide's format had nowhere to put the first and last date.
- Added columns so that every type appears, plus a constant column, one with many
  missing values, and `price` as a target.

Leakage suspects are not here, because finding them needs the target and a split.
