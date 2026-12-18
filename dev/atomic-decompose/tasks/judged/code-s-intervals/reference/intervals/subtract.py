"""The ranges that lie in one set of intervals and not in another."""
from .normal import normalize


def subtract(a, b):
    out = []
    holes = normalize(b)
    for start, end in normalize(a):
        for hole_start, hole_end in holes:
            if hole_end <= start or hole_start >= end:
                continue
            if hole_start > start:
                out.append((start, hole_start))
            start = max(start, hole_end)
            if start >= end:
                break
        if start < end:
            out.append((start, end))
    return out
