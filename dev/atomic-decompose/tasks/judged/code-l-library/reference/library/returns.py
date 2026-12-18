"""Returns: one book, every book of a member, and which returns were late."""


def return_book(state, book_id, member_id, today):
    for loan in state["loans"]:
        if loan["book"] == book_id and loan["member"] == member_id and loan["returned"] is None:
            if today < loan["out"]:
                raise ValueError("a book cannot come back before it went out")
            loan["returned"] = today
            return loan
    raise ValueError(f"member {member_id} does not have {book_id} out")


def return_all(state, member_id, today):
    returned = []
    for loan in state["loans"]:
        if loan["member"] == member_id and loan["returned"] is None:
            if today < loan["out"]:
                raise ValueError("a book cannot come back before it went out")
            loan["returned"] = today
            returned.append(loan)
    return returned


def was_late(loan):
    return loan["returned"] is not None and loan["returned"] > loan["due"]


def late_returns(state, member_id=None):
    late = [loan for loan in state["loans"] if was_late(loan) and (member_id is None or loan["member"] == member_id)]
    return sorted(late, key=lambda loan: (loan["returned"], loan["book"], loan["member"]))
