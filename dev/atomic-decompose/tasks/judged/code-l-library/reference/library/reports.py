"""Plain-text reports built from the state."""
import datetime


def _money(cents):
    return f"{cents // 100}.{cents % 100:02d}"


def _days_late(due, today):
    return (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(due)).days


def _open(state):
    return [loan for loan in state["loans"] if loan["returned"] is None]


def summary(state, today):
    books = state["books"].values()
    overdue = sum(1 for loan in _open(state) if loan["due"] < today)
    lines = [f"Books: {len(state['books'])} titles, {sum(b['copies'] for b in books)} copies, {len(_open(state))} on loan",
             f"Members: {len(state['members'])}", f"Overdue loans: {overdue}", f"Reservations: {len(state['reservations'])}",
             f"Fines owed: {_money(sum(state['fines'].values()))}"]
    return "".join(line + "\n" for line in lines)


def overdue_report(state, today):
    late = sorted((loan for loan in _open(state) if loan["due"] < today), key=lambda l: (l["due"], l["book"], l["member"]))
    if not late:
        return "No overdue loans.\n"
    lines = [f"Overdue on {today}:"]
    lines += [f"  {l['book']} {l['member']} due {l['due']} ({_days_late(l['due'], today)} days late)" for l in late]
    return "".join(line + "\n" for line in lines)


def member_statement(state, member_id, today):
    if member_id not in state["members"]:
        raise KeyError(member_id)
    member = state["members"][member_id]
    loans = [loan for loan in _open(state) if loan["member"] == member_id]
    reserved = [r["book"] for r in state["reservations"] if r["member"] == member_id]
    lines = [f"Member: {member['name']} ({member_id})", f"Loans out: {len(loans)}"]
    for loan in loans:
        late = f" ({_days_late(loan['due'], today)} days late)" if loan["due"] < today else ""
        lines.append(f"  {loan['book']} due {loan['due']}{late}")
    lines.append(f"Reservations: {len(reserved)}")
    lines += [f"  {book}" for book in reserved]
    lines.append(f"Fines owed: {_money(state['fines'].get(member_id, 0))}")
    return "".join(line + "\n" for line in lines)
