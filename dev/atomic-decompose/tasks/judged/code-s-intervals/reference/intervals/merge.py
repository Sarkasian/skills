"""The union of a list of intervals."""
from .normal import normalize


def merge(intervals):
    return normalize(intervals)
