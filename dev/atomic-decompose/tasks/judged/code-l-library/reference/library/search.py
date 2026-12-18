"""Searching books and members."""


def _matches(words, *fields):
    lowered = [field.lower() for field in fields]
    return all(any(word in field for field in lowered) for word in words)


def search_books(state, text):
    words = text.lower().split()
    found = [b for b in state["books"].values() if _matches(words, b["title"], b["author"])]
    return sorted(found, key=lambda b: (b["title"], b["author"], b["id"]))


def books_by_author(state, author):
    wanted = author.strip().lower()
    found = [b for b in state["books"].values() if b["author"].lower() == wanted]
    return sorted(found, key=lambda b: (b["year"], b["title"], b["id"]))


def books_in_years(state, first, last):
    found = [b for b in state["books"].values() if first <= b["year"] <= last]
    return sorted(found, key=lambda b: (b["year"], b["title"], b["id"]))


def search_members(state, text):
    words = text.lower().split()
    found = [m for m in state["members"].values() if _matches(words, m["name"])]
    return sorted(found, key=lambda m: (m["name"], m["id"]))
