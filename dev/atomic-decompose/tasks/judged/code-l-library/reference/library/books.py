"""The catalogue: the empty state, and books added, changed and removed."""


def new_state():
    return {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}


def _check_id(value, what):
    if not isinstance(value, str) or not value or any(c.isspace() for c in value):
        raise ValueError(f"{what} id must be a non-empty string without whitespace")


def _check_count(value, what, low):
    if not isinstance(value, int) or isinstance(value, bool) or value < low:
        raise ValueError(f"{what} must be an integer of {low} or more")


def _open_loans(state, book_id):
    return sum(1 for loan in state["loans"] if loan["book"] == book_id and loan["returned"] is None)


def add_book(state, book_id, title, author, year, copies=1):
    _check_id(book_id, "book")
    if book_id in state["books"]:
        raise ValueError(f"book {book_id} exists")
    title, author = title.strip(), author.strip()
    if not title or not author:
        raise ValueError("title and author must not be empty")
    if not isinstance(year, int) or isinstance(year, bool) or not 1 <= year <= 9999:
        raise ValueError("year must be an integer from 1 to 9999")
    _check_count(copies, "copies", 1)
    book = {"id": book_id, "title": title, "author": author, "year": year, "copies": copies}
    state["books"][book_id] = book
    return book


def find_book(state, book_id):
    if book_id not in state["books"]:
        raise KeyError(book_id)
    return state["books"][book_id]


def set_copies(state, book_id, copies):
    book = find_book(state, book_id)
    _check_count(copies, "copies", 1)
    if copies < _open_loans(state, book_id):
        raise ValueError("fewer copies than are on loan")
    book["copies"] = copies
    return book


def remove_book(state, book_id):
    find_book(state, book_id)
    if _open_loans(state, book_id):
        raise ValueError(f"book {book_id} is on loan")
    del state["books"][book_id]
    state["reservations"][:] = [r for r in state["reservations"] if r["book"] != book_id]
