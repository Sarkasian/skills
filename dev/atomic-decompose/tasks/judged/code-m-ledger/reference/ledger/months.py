"""Totals by month."""


def totals_by_month(entries):
    totals = {}
    for entry in entries:
        month = entry["date"][:7]
        totals[month] = totals.get(month, 0) + entry["amount"]
    return {key: totals[key] for key in sorted(totals)}


def largest_month(entries):
    totals = totals_by_month(entries)
    if not totals:
        return None
    best = max(totals.values())
    for key, total in totals.items():
        if total == best:
            return key, total
