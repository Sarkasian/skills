"""Rectangles of cells, as (column, row) pairs."""


def normalize(a, b):
    (c1, r1), (c2, r2) = a, b
    return (min(c1, c2), min(r1, r2)), (max(c1, c2), max(r1, r2))


def size(a, b):
    (c1, r1), (c2, r2) = normalize(a, b)
    return r2 - r1 + 1, c2 - c1 + 1


def expand(a, b):
    (c1, r1), (c2, r2) = normalize(a, b)
    return [(col, row) for row in range(r1, r2 + 1) for col in range(c1, c2 + 1)]


def contains(a, b, cell):
    (c1, r1), (c2, r2) = normalize(a, b)
    col, row = cell
    return c1 <= col <= c2 and r1 <= row <= r2


def intersect(a, b, c, d):
    (c1, r1), (c2, r2) = normalize(a, b)
    (c3, r3), (c4, r4) = normalize(c, d)
    left, right = max(c1, c3), min(c2, c4)
    top, bottom = max(r1, r3), min(r2, r4)
    if left > right or top > bottom:
        return None
    return (left, top), (right, bottom)


def offset(a, b, rows, cols):
    (c1, r1), (c2, r2) = normalize(a, b)
    if c1 + cols < 1 or r1 + rows < 1:
        raise ValueError("the range would leave the sheet")
    return (c1 + cols, r1 + rows), (c2 + cols, r2 + rows)
