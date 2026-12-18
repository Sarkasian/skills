"""Reservations: a queue of members for each book."""
import datetime


def queue(state, book_id):
    return [r["member"] for r in state["reservations"] if r["book"] == book_id]


def next_in_line(state, book_id):
    waiting = queue(state, book_id)
    return waiting[0] if waiting else None


def reserve(state, book_id, member_id, today):
    if book_id not in state["books"]:
        raise KeyError(book_id)
    if member_id not in state["members"]:
        raise KeyError(member_id)
    if any(loan["book"] == book_id and loan["member"] == member_id and loan["returned"] is None for loan in state["loans"]):
        raise ValueError(f"member {member_id} already has {book_id} out")
    if member_id in queue(state, book_id):
        raise ValueError(f"member {member_id} already reserved {book_id}")
    state["reservations"].append({"book": book_id, "member": member_id, "placed": today})
    return len(queue(state, book_id))


def cancel(state, book_id, member_id):
    for i, r in enumerate(state["reservations"]):
        if r["book"] == book_id and r["member"] == member_id:
            del state["reservations"][i]
            return
    raise ValueError(f"member {member_id} has no reservation for {book_id}")


def expire_reservations(state, today, keep_days=30):
    now = datetime.date.fromisoformat(today)
    keep = [r for r in state["reservations"] if (now - datetime.date.fromisoformat(r["placed"])).days <= keep_days]
    dropped = len(state["reservations"]) - len(keep)
    state["reservations"][:] = keep
    return dropped
