"""Totals by category."""


def totals_by_category(entries):
    totals = {}
    for entry in entries:
        totals[entry["category"]] = totals.get(entry["category"], 0) + entry["amount"]
    return {key: totals[key] for key in sorted(totals)}


def largest_category(entries):
    totals = totals_by_category(entries)
    if not totals:
        return None
    best = max(totals.values())
    for key, total in totals.items():
        if total == best:
            return key, total
