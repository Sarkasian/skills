"""Reading a table and profiling its columns."""
import csv
import datetime
import re

INT = re.compile(r"-?[0-9]+")
FLOAT = re.compile(r"-?[0-9]+(\.[0-9]+)?")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def read_table(path):
    with open(path, encoding="utf-8", newline="") as f:
        lines = [[field.strip() for field in row] for row in csv.reader(f) if row]
    if not lines:
        raise ValueError("no header line")
    header, rows = lines[0], lines[1:]
    for row in rows:
        if len(row) != len(header):
            raise ValueError(f"a row has {len(row)} fields, the header {len(header)}")
    return header, rows


def is_date(value):
    if not DATE.fullmatch(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def column_type(values):
    if not values:
        return "text"
    for name, fits in (("int", INT.fullmatch), ("float", FLOAT.fullmatch), ("date", is_date)):
        if all(fits(v) for v in values):
            return name
    return "text"


def profile_columns(header, rows):
    profile = []
    for i, name in enumerate(header):
        column = [row[i] for row in rows]
        present = [v for v in column if v != ""]
        nulls = len(column) - len(present)
        profile.append({"name": name, "type": column_type(present), "nulls": nulls,
                        "null_pct": round(100 * nulls / len(rows), 1) if rows else 0.0,
                        "distinct": len(set(present))})
    return profile
