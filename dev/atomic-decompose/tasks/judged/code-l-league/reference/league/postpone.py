"""Postponements and rescheduling."""


def _find(season, round_no, home, away):
    for f in season["fixtures"]:
        if f["round"] == round_no and f["home"] == home and f["away"] == away:
            return f
    raise KeyError((round_no, home, away))


def postpone(season, round_no, home, away):
    f = _find(season, round_no, home, away)
    if f["status"] != "scheduled":
        raise ValueError("only a scheduled fixture can be postponed")
    f["status"] = "postponed"
    return f


def reschedule(season, round_no, home, away, new_round):
    f = _find(season, round_no, home, away)
    if not isinstance(new_round, int) or isinstance(new_round, bool) or new_round < 1:
        raise ValueError("the round must be an integer of 1 or more")
    if f["status"] != "postponed":
        raise ValueError("only a postponed fixture can be rescheduled")
    f["round"], f["status"] = new_round, "scheduled"
    return f


def postponed(season):
    return [f for f in season["fixtures"] if f["status"] == "postponed"]


def next_free_round(season):
    return max((f["round"] for f in season["fixtures"]), default=0) + 1


def rounds_complete(season):
    rounds = {}
    for f in season["fixtures"]:
        rounds.setdefault(f["round"], []).append(f["status"] in ("played", "forfeit"))
    return sorted(r for r, done in rounds.items() if all(done))
