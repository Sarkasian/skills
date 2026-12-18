"""CSV in and out, and computing one file into another."""
import csv

from .errors import format_value
from .evaluate import evaluate
from .names import make_name, parse_name


def read_sheet(path):
    sheet = {}
    with open(path, encoding="utf-8", newline="") as f:
        for row_number, row in enumerate(csv.reader(f), 1):
            for col_number, text in enumerate(row, 1):
                if text != "":
                    sheet[make_name(col_number, row_number)] = text
    return sheet


def write_sheet(cells, path):
    places = {parse_name(name): text for name, text in cells.items()}
    rows = max((r for _, r in places), default=0)
    cols = max((c for c, _ in places), default=0)
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        for r in range(1, rows + 1):
            writer.writerow([places.get((c, r), "") for c in range(1, cols + 1)])


def compute(src, dst):
    values = evaluate(read_sheet(src))
    write_sheet({name: format_value(v) for name, v in values.items()}, dst)
    return values
