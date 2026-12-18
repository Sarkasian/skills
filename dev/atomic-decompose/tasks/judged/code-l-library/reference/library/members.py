"""Members: added, renamed, removed and listed."""
import datetime
import re

DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _real_date(text):
    if not isinstance(text, str) or not DATE.match(text):
        return False
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def add_member(state, member_id, name, joined):
    if not isinstance(member_id, str) or not member_id or any(c.isspace() for c in member_id):
        raise ValueError("member id must be a non-empty string without whitespace")
    if member_id in state["members"]:
        raise ValueError(f"member {member_id} exists")
    name = name.strip()
    if not name:
        raise ValueError("name must not be empty")
    if not _real_date(joined):
        raise ValueError("joined must be a date YYYY-MM-DD")
    member = {"id": member_id, "name": name, "joined": joined}
    state["members"][member_id] = member
    return member


def find_member(state, member_id):
    if member_id not in state["members"]:
        raise KeyError(member_id)
    return state["members"][member_id]


def rename_member(state, member_id, name):
    member = find_member(state, member_id)
    name = name.strip()
    if not name:
        raise ValueError("name must not be empty")
    member["name"] = name
    return member


def remove_member(state, member_id):
    find_member(state, member_id)
    if any(loan["member"] == member_id and loan["returned"] is None for loan in state["loans"]):
        raise ValueError(f"member {member_id} has books out")
    if state["fines"].get(member_id, 0) > 0:
        raise ValueError(f"member {member_id} owes a fine")
    del state["members"][member_id]
    state["reservations"][:] = [r for r in state["reservations"] if r["member"] != member_id]


def list_members(state):
    return sorted(state["members"].values(), key=lambda m: (m["name"], m["id"]))
