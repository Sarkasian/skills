# CSV profile

Write a Python package `csvprofile` in this folder that profiles a CSV file: for each column its type, how many values are missing and how many are distinct; for each id column the values that appear in more than one row; and a Markdown report that ends with the problems to fix. Standard library only, Python 3.9 or later.

There is no user to ask. Where this text leaves something open, decide for yourself and keep to your decision.

## Layout

The package folder `csvprofile/` is already here with an empty `__init__.py`. It gets three modules, and each function is imported from its module (`from csvprofile.columns import read_table`, and so on):

- `csvprofile/columns.py` holds `read_table` and `profile_columns`.
- `csvprofile/duplicates.py` holds `id_columns` and `duplicates`.
- `csvprofile/report.py` holds `column_table`, `problems` and `report`.

`data/` holds two files to try it on, `orders.csv` and `customers.csv`; each has something wrong with it.

## Reading

A table is a CSV file, UTF-8, read with the `csv` module's default dialect. Its first line is the header, the column names; every later line is one row with as many fields as the header.

`read_table(path)` returns a pair `(header, rows)`: the header as a list of the column names and the rows as a list of lists of strings, in file order, every name and field with surrounding whitespace removed. Blank lines (no fields at all, as the `csv` module gives for an empty line) are skipped. A file with no header line (empty, or only blank lines) raises `ValueError`, and so does a row whose number of fields differs from the header's.

## Columns

A value is missing when it is the empty string. `profile_columns(header, rows)` returns a list with one dict per column, in header order, with these keys:

- `"name"`: the column name.
- `"type"`: the type of the values that are not missing, the first of these that fits every one of them: `"int"` (an optional `-` then one or more digits), `"float"` (an optional `-`, one or more digits, and optionally a `.` followed by one or more digits: `47.00`, `-0.5`, and also `3`, but `int` is tried first), `"date"` (a real calendar date written as four digits, a dash, two digits, a dash, two digits: `2024-02-30` and `2024-2-3` are not), else `"text"`. A column whose values are all missing, or that has no rows, is `"text"`.
- `"nulls"`: how many values are missing.
- `"null_pct"`: the missing values as a percentage of the rows, `round(100 * nulls / len(rows), 1)` as a `float`; `0.0` when there are no rows.
- `"distinct"`: how many different values there are among those that are not missing.

## Duplicates

- `id_columns(header)` returns the names in the header that are exactly `id` or end in `_id`, in header order.
- `duplicates(header, rows)` returns a dict with one key per id column, in header order, mapping each value of that column that appears in more than one row to the list of the numbers of those rows, ascending. Rows are numbered from 1, the first row after the header being row 1. Missing values never count as duplicates of each other. An id column with no duplicated value maps to `{}`; a header with no id column gives `{}`.

## Report

- `column_table(profile)` returns a Markdown table as text, every line ended by a newline: the line `| column | type | nulls | null % | distinct |`, the line `| --- | --- | --- | --- | --- |`, then one line per column in order, `| NAME | TYPE | NULLS | NULL_PCT | DISTINCT |`, with `null_pct` written with one digit after the point (`10.0`, `0.0`).
- `problems(profile, dupes, threshold=1.0)` returns a list of strings, the problems to fix, in this order: first, when the first column of `profile` is an id column (the table's own key; the other id columns refer to other tables, and a value repeated in them is not a problem), one string per value duplicated in it according to `dupes`, in the order of their first rows, `duplicate COLUMN VALUE in rows 39, 40, 41` (the row numbers joined by a comma and a space); then one string per column in `profile`, in order, whose `null_pct` is above `threshold`: `email is 10.0% null` (the percentage with one digit after the point). With nothing to report, the empty list.
- `report(path)` reads the file with `read_table`, profiles it, and returns: a first line `# NAME` with the file name without its folder (`# orders.csv`), a blank line, the column table, a blank line, then `Problems:` followed by one line per problem, `- ` and its text, in the order `problems` gives with the default threshold; with no problems the line `No problems.` instead. Every line ends with a newline.
