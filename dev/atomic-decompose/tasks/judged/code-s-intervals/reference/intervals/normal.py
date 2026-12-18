"""The normal form shared by the four functions: sorted, disjoint, no empty interval."""


def normalize(intervals):
    """The union of the given intervals in normal form; ValueError for a pair with start > end."""
    kept = []
    for pair in intervals:
        start, end = pair
        if start > end:
            raise ValueError(f"interval start is after its end: {tuple(pair)!r}")
        if start < end:
            kept.append((start, end))
    kept.sort()
    out = []
    for start, end in kept:
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out
