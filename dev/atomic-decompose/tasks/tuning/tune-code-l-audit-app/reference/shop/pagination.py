"""Paging through a list of rows."""


def page(rows, number, size=20):
    """The rows of one page; pages are counted from 1."""
    if number < 1 or size < 1:
        raise ValueError("page number and size must be 1 or more")
    start = (number - 1) * size
    return rows[start:start + size]
