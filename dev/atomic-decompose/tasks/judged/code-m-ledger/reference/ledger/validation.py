"""Why a row must be rejected."""
import datetime
import re

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
AMOUNT = re.compile(r"^-?\d+(\.\d{1,2})?$")


def _real_date(text):
    if not DATE.match(text):
        return False
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def row_problem(row):
    if len(row) != 4:
        return "wrong number of fields"
    date, description, category, amount = (field.strip() for field in row)
    if not _real_date(date):
        return "bad date"
    if not description:
        return "missing description"
    if not category:
        return "missing category"
    if not AMOUNT.match(amount):
        return "bad amount"
    return None
