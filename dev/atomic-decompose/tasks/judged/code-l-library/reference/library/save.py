"""Saving the state as JSON, and exporting lists as CSV."""
import csv
import json


def save(state, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, sort_keys=True)
        f.write("\n")


def _write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def export_books_csv(state, path):
    books = sorted(state["books"].values(), key=lambda b: b["id"])
    _write_csv(path, ["id", "title", "author", "year", "copies"],
               [[b["id"], b["title"], b["author"], b["year"], b["copies"]] for b in books])
    return len(books)


def export_members_csv(state, path):
    members = sorted(state["members"].values(), key=lambda m: m["id"])
    _write_csv(path, ["id", "name", "joined"], [[m["id"], m["name"], m["joined"]] for m in members])
    return len(members)
