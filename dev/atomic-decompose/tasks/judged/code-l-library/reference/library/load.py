"""Loading the state from JSON, and importing books from CSV."""
import csv
import json
import os

SHAPE = {"books": dict, "members": dict, "loans": list, "reservations": list, "fines": dict, "history": list}
BOOKS_HEADER = ["id", "title", "author", "year", "copies"]


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def load(path):
    with open(path, encoding="utf-8") as f:
        try:
            state = json.load(f)
        except ValueError as e:
            raise ValueError(f"{path} is not valid JSON: {e}")
    if not isinstance(state, dict) or set(state) != set(SHAPE):
        raise ValueError(f"{path} must hold one object with the keys {', '.join(sorted(SHAPE))}")
    for key, kind in SHAPE.items():
        if not isinstance(state[key], kind):
            raise ValueError(f"{path}: {key} must be a {kind.__name__}")
    if not all(_is_int(cents) for cents in state["fines"].values()):
        raise ValueError(f"{path}: fines must be whole cents")
    return state


def load_or_new(path):
    if not os.path.exists(path):
        return {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    return load(path)


def import_books_csv(state, path):
    added = 0
    with open(path, encoding="utf-8", newline="") as f:
        rows = csv.reader(f)
        if next(rows, None) != BOOKS_HEADER:
            raise ValueError(f"{path}: the header must be {','.join(BOOKS_HEADER)}")
        for row in rows:
            if not row:
                continue
            if len(row) != 5:
                raise ValueError(f"{path}: a row has {len(row)} fields, not 5")
            book_id, title, author, year, copies = (field.strip() for field in row)
            if not year.isdigit() or not copies.isdigit():
                raise ValueError(f"{path}: year and copies must be whole numbers")
            if book_id in state["books"]:
                continue
            state["books"][book_id] = {"id": book_id, "title": title, "author": author, "year": int(year), "copies": int(copies)}
            added += 1
    return added
