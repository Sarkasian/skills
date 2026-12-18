# Expense ledger

Write a Python package `ledger` in this folder that reads an expense ledger from a CSV file, leaves out the rows that are wrong and says why, sums the rest by category and by month, handles money without floating-point error, and prints a plain-text report. Standard library only, Python 3.9 or later. Amounts are `decimal.Decimal` throughout: never `float`.

There is no user to ask. Where this text leaves something open, decide for yourself and keep to your decision.

## Layout

The package folder `ledger/` is already here with an empty `__init__.py`. It gets six modules, and each function is imported from its module (`from ledger.money import format_money`, and so on):

- `ledger/reading.py` holds `read_ledger`.
- `ledger/validation.py` holds `row_problem`.
- `ledger/categories.py` holds `totals_by_category` and `largest_category`.
- `ledger/months.py` holds `totals_by_month` and `largest_month`.
- `ledger/money.py` holds `round_money`, `format_money` and `split_evenly`.
- `ledger/report.py` holds `report`.

## The file

A ledger is a CSV file, UTF-8, read with the `csv` module's default dialect. Its first line is the header, exactly `date,description,category,amount`; a file whose first line is anything else raises `ValueError`. Every later line is one entry with those four fields: the date as `YYYY-MM-DD`, a free-text description, a category name, and the amount as a decimal number with at most two digits after the point, optionally negative (a refund). `sample.csv` in this folder is an example and holds a few wrong rows on purpose.

## Rejecting

`row_problem(row)` takes one row as the `csv` module gives it, a list of field strings, and returns the reason it must be rejected, or `None` for a good row. The reason is the first of these that applies, exactly as written here:

1. `"wrong number of fields"`: the row does not have exactly four fields.
2. `"bad date"`: the date, with surrounding whitespace removed, is not a real calendar date written as four digits, a dash, two digits, a dash, two digits. `2024-02-30` and `2024-2-3` are bad; `2024-02-29` is good.
3. `"missing description"`: the description is empty after removing surrounding whitespace.
4. `"missing category"`: the category is empty after removing surrounding whitespace.
5. `"bad amount"`: the amount, with surrounding whitespace removed, is not an optional `-`, one or more digits, and optionally a `.` followed by one or two digits. `12`, `12.5`, `-3.00` and `0.07` are good; `abc`, `1,000`, `1.234`, `.5`, `+3` and an empty amount are bad.

## Reading

`read_ledger(path)` reads the file and returns a pair `(entries, rejected)`.

`entries` is a list, in file order, of one dict per row that `row_problem` accepts, with the keys `"date"` (the string with surrounding whitespace removed), `"description"`, `"category"` (both with surrounding whitespace removed) and `"amount"` (a `Decimal` of the amount with surrounding whitespace removed).

`rejected` is a list, in file order, of one `(line_number, reason)` tuple per row that `row_problem` rejects, with the reason it gave. Line numbers count from 1 and the header is line 1, so the first entry row is line 2. Blank rows (no fields at all, as the `csv` module gives for an empty line) are skipped and neither accepted nor rejected.

## Totals

- `totals_by_category(entries)` returns a dict mapping each category that appears to the sum of its amounts, with the keys in alphabetical order (plain string sort).
- `largest_category(entries)` returns the `(category, total)` pair with the largest total, the alphabetically first of them when several share it, or `None` when there are no entries.
- `totals_by_month(entries)` returns a dict mapping each month that appears, as `YYYY-MM`, to the sum of that month's amounts, with the keys in ascending order.
- `largest_month(entries)` returns the `(month, total)` pair with the largest total, the earliest of them when several share it, or `None` when there are no entries.

Sums are exact `Decimal` sums of the amounts.

## Money

- `round_money(value)` takes a `Decimal`, an `int` or a string that `Decimal` accepts and returns a `Decimal` with exactly two digits after the point, rounding half away from zero: `2.345` gives `2.35`, `2.344` gives `2.34`, `-2.345` gives `-2.35`, `7` gives `7.00`.
- `format_money(value)` returns `round_money(value)` as text with a comma between every group of three digits before the point, always two digits after it, and a leading `-` for a negative value: `1234.5` gives `1,234.50`, `-1234567` gives `-1,234,567.00`, `0` gives `0.00`, `-0.001` gives `0.00` (there is no negative zero).
- `split_evenly(total, n)` splits `round_money(total)` into `n` shares, each a `Decimal` with two digits after the point, that add up to it exactly, where no two shares differ by more than `0.01` and the larger shares come first: `split_evenly("10.00", 3)` gives `[3.34, 3.33, 3.33]` and `split_evenly("-10.00", 3)` gives `[-3.33, -3.33, -3.34]`. `n` below 1 raises `ValueError`.

## Report

`report(entries)` returns the text below, every line ended by a newline, with the earliest and latest date among the entries, the exact sum of all amounts, and the two tables in the order their dicts give. Each table line is two spaces, the name, a colon, a space and the amount; every amount goes through `format_money`.

```
Entries: 4 (2024-01-05 to 2024-02-10)
Total: 1,234.50

By category:
  food: 400.00
  rent: 834.50

By month:
  2024-01: 500.00
  2024-02: 734.50
```

With no entries the report is exactly `No entries.` followed by a newline.
