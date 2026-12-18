"""The plain-text report."""
from .categories import totals_by_category
from .money import format_money
from .months import totals_by_month


def report(entries):
    if not entries:
        return "No entries.\n"
    dates = [entry["date"] for entry in entries]
    total = sum(entry["amount"] for entry in entries)
    lines = [f"Entries: {len(entries)} ({min(dates)} to {max(dates)})", f"Total: {format_money(total)}", "", "By category:"]
    lines += [f"  {name}: {format_money(amount)}" for name, amount in totals_by_category(entries).items()]
    lines += ["", "By month:"]
    lines += [f"  {name}: {format_money(amount)}" for name, amount in totals_by_month(entries).items()]
    return "".join(line + "\n" for line in lines)
