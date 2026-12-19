"""The Markdown report and its list of problems."""
import os

from csvprofile.columns import profile_columns, read_table
from csvprofile.duplicates import duplicates


def column_table(profile):
    lines = ["| column | type | nulls | null % | distinct |", "| --- | --- | --- | --- | --- |"]
    for c in profile:
        lines.append(f"| {c['name']} | {c['type']} | {c['nulls']} | {c['null_pct']:.1f} | {c['distinct']} |")
    return "".join(line + "\n" for line in lines)


def problems(profile, dupes, threshold=1.0):
    out = []
    key = profile[0]["name"] if profile else None
    for value, rows in sorted(dupes.get(key, {}).items(), key=lambda kv: kv[1][0]):
        out.append(f"duplicate {key} {value} in rows {', '.join(str(r) for r in rows)}")
    for c in profile:
        if c["null_pct"] > threshold:
            out.append(f"{c['name']} is {c['null_pct']:.1f}% null")
    return out


def report(path):
    header, rows = read_table(path)
    profile = profile_columns(header, rows)
    found = problems(profile, duplicates(header, rows))
    text = f"# {os.path.basename(path)}\n\n{column_table(profile)}\n"
    if found:
        return text + "Problems:\n" + "".join(f"- {p}\n" for p in found)
    return text + "No problems.\n"
