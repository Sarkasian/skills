"""Borrowing limits: whether a member may take another book out."""


def _open(state, member_id):
    return [loan for loan in state["loans"] if loan["member"] == member_id and loan["returned"] is None]


def can_borrow(state, member_id, today, max_loans=5, max_fine=500):
    if member_id not in state["members"]:
        return "unknown member"
    if state["fines"].get(member_id, 0) > max_fine:
        return "owes too much"
    loans = _open(state, member_id)
    if any(loan["due"] < today for loan in loans):
        return "has overdue loans"
    if len(loans) >= max_loans:
        return "too many loans"
    return None


def loans_left(state, member_id, max_loans=5):
    return max(0, max_loans - len(_open(state, member_id)))


def blocked_members(state, today, max_loans=5, max_fine=500):
    blocked = []
    for member_id in sorted(state["members"]):
        reason = can_borrow(state, member_id, today, max_loans, max_fine)
        if reason is not None:
            blocked.append((member_id, reason))
    return blocked
