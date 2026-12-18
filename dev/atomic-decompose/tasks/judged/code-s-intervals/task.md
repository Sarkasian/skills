# Interval utilities

Write a Python package `intervals` in this folder with four functions that work on sets of ranges on the number line. Standard library only, Python 3.9 or later.

There is no user to ask. Where this text leaves something open, decide for yourself and keep to your decision.

## Layout

The package folder `intervals/` is already here with an empty `__init__.py`. Each function lives in a module of its own, and is imported from it:

- `intervals/merge.py` holds `merge`: `from intervals.merge import merge`.
- `intervals/intersect.py` holds `intersect`.
- `intervals/subtract.py` holds `subtract`.
- `intervals/length.py` holds `total_length`.

You may add helper modules of your own beside these.

## What an interval is

An interval is a pair `(start, end)` of numbers, `int` or `float`, with `start <= end`. It stands for the half-open range from `start` up to but not including `end`, so `(1, 3)` holds 1 and 2.5 but not 3, and `(3, 3)` holds nothing. A pair may be given as a tuple or as a two-element list. A pair whose `start` is greater than its `end` is invalid: every function raises `ValueError` when it meets one, in any of its arguments.

Every function takes lists of intervals in any order; the intervals in a list may overlap, touch, repeat or be empty. The input lists and their pairs are never changed.

Every function that returns intervals returns a list of tuples `(start, end)` in a normal form: sorted by `start`, no two of them overlapping or touching (two ranges that touch, like `(1, 3)` and `(3, 5)`, are given as one, `(1, 5)`), and no empty interval among them. An empty result is `[]`. Numbers keep their type: the result for integer inputs holds integers.

## The functions

`merge(intervals)` returns the union of the intervals in normal form. `merge([(5, 7), (1, 3), (2, 4), (7, 7)])` is `[(1, 4), (5, 7)]`; `merge([(1, 3), (3, 5)])` is `[(1, 5)]`; `merge([(2, 2)])` and `merge([])` are `[]`.

`intersect(a, b)` returns, in normal form, the ranges that lie in both the union of `a` and the union of `b`. `intersect([(1, 5)], [(3, 8)])` is `[(3, 5)]`; `intersect([(1, 3)], [(3, 5)])` is `[]`, since the two only touch; `intersect([(0, 10)], [(1, 2), (4, 6)])` is `[(1, 2), (4, 6)]`.

`subtract(a, b)` returns, in normal form, the ranges that lie in the union of `a` and not in the union of `b`. `subtract([(1, 10)], [(3, 5)])` is `[(1, 3), (5, 10)]`; `subtract([(1, 5)], [(1, 5)])` is `[]`; `subtract([(1, 5)], [])` is `[(1, 5)]`; `subtract([(1, 5)], [(0, 2), (4, 9)])` is `[(2, 4)]`.

`total_length(intervals)` returns the total length of the union of the intervals: every point is counted once however many intervals hold it. `total_length([(1, 3), (2, 5)])` is `4`, `total_length([(0, 1), (0, 1)])` is `1`, `total_length([(0.5, 2)])` is `1.5` and `total_length([])` is `0`.
