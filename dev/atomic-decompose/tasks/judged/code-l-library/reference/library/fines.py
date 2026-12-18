"""Fines, in whole cents."""
import datetime


def _cents(value):
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValueError("the amount must be an integer of 1 or more cents")


def fine_for(loan, today, rate=25, cap=1000):
    end = loan["returned"] if loan["returned"] is not None else today
    late = (datetime.date.fromisoformat(end) - datetime.date.fromisoformat(loan["due"])).days
    return min(max(0, late) * rate, cap)


def owed(state, member_id):
    return state["fines"].get(member_id, 0)


def charge(state, member_id, cents):
    _cents(cents)
    state["fines"][member_id] = owed(state, member_id) + cents
    return state["fines"][member_id]


def pay(state, member_id, cents):
    _cents(cents)
    balance = owed(state, member_id)
    if cents > balance:
        raise ValueError(f"member {member_id} owes only {format_cents(balance)}")
    balance -= cents
    if balance:
        state["fines"][member_id] = balance
    else:
        state["fines"].pop(member_id, None)
    return balance


def waive(state, member_id):
    return state["fines"].pop(member_id, 0)


def format_cents(cents):
    sign = "-" if cents < 0 else ""
    return f"{sign}{abs(cents) // 100}.{abs(cents) % 100:02d}"


def debtors(state):
    owing = [(member, cents) for member, cents in state["fines"].items() if cents > 0]
    return sorted(owing, key=lambda pair: (-pair[1], pair[0]))
