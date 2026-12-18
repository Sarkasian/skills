"""Reading a ledger file into entries and rejected rows."""
import csv
from decimal import Decimal

from .validation import row_problem

HEADER = ["date", "description", "category", "amount"]


def read_ledger(path):
    entries, rejected = [], []
    with open(path, encoding="utf-8", newline="") as f:
        rows = csv.reader(f)
        header = next(rows, None)
        if header != HEADER:
            raise ValueError(f"bad header: expected {','.join(HEADER)}")
        for number, row in enumerate(rows, 2):
            if not row:
                continue
            problem = row_problem(row)
            if problem is not None:
                rejected.append((number, problem))
                continue
            date, description, category, amount = (field.strip() for field in row)
            entries.append({"date": date, "description": description, "category": category, "amount": Decimal(amount)})
    return entries, rejected
