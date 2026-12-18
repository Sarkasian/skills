"""The total length of the union of a list of intervals."""
from .normal import normalize


def total_length(intervals):
    total = 0
    for start, end in normalize(intervals):
        total += end - start
    return total
