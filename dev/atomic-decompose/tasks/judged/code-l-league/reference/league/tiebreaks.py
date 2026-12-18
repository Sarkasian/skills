"""Ordering table rows and finding ties."""

DEFAULT = ("points", "diff", "for")


def _key(criteria):
    return lambda row: tuple(-row[c] for c in criteria) + (row["team"],)


def sort_rows(rows, criteria=DEFAULT):
    return sorted(rows, key=_key(criteria))


def _same(a, b, criteria):
    return all(a[c] == b[c] for c in criteria)


def ties(rows, criteria=DEFAULT):
    ordered = sort_rows(rows, criteria)
    groups, current = [], []
    for row in ordered:
        if current and _same(current[-1], row, criteria):
            current.append(row)
        else:
            if len(current) > 1:
                groups.append([r["team"] for r in current])
            current = [row]
    if len(current) > 1:
        groups.append([r["team"] for r in current])
    return groups


def positions(rows, criteria=DEFAULT):
    ordered = sort_rows(rows, criteria)
    result, shared = {}, 1
    for i, row in enumerate(ordered, 1):
        if i > 1 and not _same(ordered[i - 2], row, criteria):
            shared = i
        result[row["team"]] = shared
    return result
