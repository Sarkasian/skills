"""Forfeits: an awarded result, and who keeps forfeiting."""


def forfeit(season, round_no, home, away, by, goals=3):
    found = None
    for f in season["fixtures"]:
        if f["round"] == round_no and f["home"] == home and f["away"] == away:
            found = f
            break
    if found is None:
        raise KeyError((round_no, home, away))
    if by not in (home, away):
        raise ValueError("the forfeiting team must be one of the two")
    if found["status"] not in ("scheduled", "postponed"):
        raise ValueError("only a scheduled or postponed fixture can be forfeited")
    found["status"], found["forfeit_by"] = "forfeit", by
    found["home_goals"], found["away_goals"] = (0, goals) if by == home else (goals, 0)
    return found


def forfeits_by(season, team):
    return sum(1 for f in season["fixtures"] if f["status"] == "forfeit" and f["forfeit_by"] == team)


def forfeit_count(season):
    counts = {}
    for f in season["fixtures"]:
        if f["status"] == "forfeit":
            counts[f["forfeit_by"]] = counts.get(f["forfeit_by"], 0) + 1
    return {team: counts[team] for team in sorted(counts)}


def expelled(season, limit=3):
    return [team for team, count in forfeit_count(season).items() if count >= limit]
