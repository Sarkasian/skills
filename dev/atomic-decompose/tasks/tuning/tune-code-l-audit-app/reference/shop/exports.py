"""CSV export of report rows."""
import csv
import io


def to_csv(rows, columns):
    """The rows (dicts) as CSV text with a header line, the given columns in order."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow(["" if row.get(column) is None else str(row.get(column)) for column in columns])
    return out.getvalue()
