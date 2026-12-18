"""Due dates: when a loan is due, how late it is, and renewals."""
import datetime


def _date(text):
    return datetime.date.fromisoformat(text)


def due_date(out, days=14, closed=()):
    if not isinstance(days, int) or isinstance(days, bool) or days < 1:
        raise ValueError("days must be an integer of 1 or more")
    day = _date(out) + datetime.timedelta(days=days)
    while day.weekday() >= 5 or day.isoformat() in closed:
        day += datetime.timedelta(days=1)
    return day.isoformat()


def days_late(due, when):
    return max(0, (_date(when) - _date(due)).days)


def overdue_loans(state, today):
    late = [loan for loan in state["loans"] if loan["returned"] is None and loan["due"] < today]
    return sorted(late, key=lambda loan: (loan["due"], loan["book"], loan["member"]))


def renew(state, loan, today, days=14, closed=()):
    if loan["returned"] is not None:
        raise ValueError("the loan is already returned")
    if loan["due"] < today:
        raise ValueError("an overdue loan cannot be renewed")
    if any(r["book"] == loan["book"] for r in state["reservations"]):
        raise ValueError(f"book {loan['book']} is reserved")
    loan["due"] = due_date(today, days, closed)
    return loan
