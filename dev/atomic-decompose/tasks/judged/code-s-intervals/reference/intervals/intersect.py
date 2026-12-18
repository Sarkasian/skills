"""The ranges that lie in both of two sets of intervals."""
from .normal import normalize


def intersect(a, b):
    first, second = normalize(a), normalize(b)
    out = []
    i = j = 0
    while i < len(first) and j < len(second):
        start = max(first[i][0], second[j][0])
        end = min(first[i][1], second[j][1])
        if start < end:
            out.append((start, end))
        if first[i][1] < second[j][1]:
            i += 1
        else:
            j += 1
    return out
