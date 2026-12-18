"""Results: finding a fixture and entering or clearing its result."""


def find_fixture(season, round_no, home, away):
    for f in season["fixtures"]:
        if f["round"] == round_no and f["home"] == home and f["away"] == away:
            return f
    raise KeyError((round_no, home, away))


def has_result(fixture):
    return fixture["status"] in ("played", "forfeit")


def results(season):
    return [f for f in season["fixtures"] if has_result(f)]


def _goals(value):
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError("goals must be an integer of 0 or more")


def record_result(season, round_no, home, away, home_goals, away_goals):
    f = find_fixture(season, round_no, home, away)
    _goals(home_goals)
    _goals(away_goals)
    if f["status"] == "forfeit":
        raise ValueError("a forfeit fixture takes no result")
    f["home_goals"], f["away_goals"], f["status"] = home_goals, away_goals, "played"
    return f


def clear_result(season, round_no, home, away):
    f = find_fixture(season, round_no, home, away)
    if f["status"] != "played":
        raise ValueError("only a played fixture can be cleared")
    f["home_goals"], f["away_goals"], f["status"] = None, None, "scheduled"
    return f
