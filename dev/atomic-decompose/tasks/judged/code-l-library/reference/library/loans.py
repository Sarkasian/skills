"""Lending: copies available, open loans, and a new loan."""


def open_loans(state, member_id=None):
    return [loan for loan in state["loans"]
            if loan["returned"] is None and (member_id is None or loan["member"] == member_id)]


def copies_available(state, book_id):
    if book_id not in state["books"]:
        raise KeyError(book_id)
    out = sum(1 for loan in open_loans(state) if loan["book"] == book_id)
    return state["books"][book_id]["copies"] - out


def holds(state, member_id, book_id):
    return any(loan["book"] == book_id for loan in open_loans(state, member_id))


def lend(state, book_id, member_id, out, due):
    if book_id not in state["books"]:
        raise KeyError(book_id)
    if member_id not in state["members"]:
        raise KeyError(member_id)
    if due <= out:
        raise ValueError("the due date must be after the day the book goes out")
    if holds(state, member_id, book_id):
        raise ValueError(f"member {member_id} already has {book_id} out")
    if copies_available(state, book_id) < 1:
        raise ValueError(f"no copy of {book_id} is available")
    loan = {"book": book_id, "member": member_id, "out": out, "due": due, "returned": None}
    state["loans"].append(loan)
    return loan
