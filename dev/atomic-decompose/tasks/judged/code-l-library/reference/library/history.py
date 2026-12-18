"""The history: a log of what happened, and questions asked of it."""

KINDS = ("lend", "return", "renew", "reserve", "cancel", "fine", "payment")


def record(state, when, kind, book=None, member=None):
    if kind not in KINDS:
        raise ValueError(f"unknown kind of event: {kind!r}")
    event = {"when": when, "kind": kind, "book": book, "member": member}
    state["history"].append(event)
    return event


def member_history(state, member_id):
    return [e for e in state["history"] if e["member"] == member_id]


def book_history(state, book_id):
    return [e for e in state["history"] if e["book"] == book_id]


def events_between(state, first, last):
    return [e for e in state["history"] if first <= e["when"] <= last]


def counts_by_kind(state):
    counts = {}
    for e in state["history"]:
        counts[e["kind"]] = counts.get(e["kind"], 0) + 1
    return {kind: counts[kind] for kind in sorted(counts)}


def last_event(state, kind=None):
    for e in reversed(state["history"]):
        if kind is None or e["kind"] == kind:
            return e
    return None
