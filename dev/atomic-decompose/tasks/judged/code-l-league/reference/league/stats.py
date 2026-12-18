"""Season statistics."""


def _results(season):
    return [f for f in season["fixtures"] if f["status"] in ("played", "forfeit")]


def summary(season):
    fixtures, done = season["fixtures"], _results(season)
    goals = sum(f["home_goals"] + f["away_goals"] for f in done)
    counts = {status: sum(1 for f in fixtures if f["status"] == status) for status in ("played", "forfeit", "postponed", "scheduled")}
    return {"teams": len(season["teams"]), "fixtures": len(fixtures), "played": counts["played"], "forfeits": counts["forfeit"],
            "postponed": counts["postponed"], "scheduled": counts["scheduled"], "goals": goals,
            "average_goals": round(goals / len(done), 2) if done else 0.0,
            "home_wins": sum(1 for f in done if f["home_goals"] > f["away_goals"]),
            "away_wins": sum(1 for f in done if f["home_goals"] < f["away_goals"]),
            "draws": sum(1 for f in done if f["home_goals"] == f["away_goals"])}


def goals_per_round(season):
    per = {}
    for f in _results(season):
        per[f["round"]] = per.get(f["round"], 0) + f["home_goals"] + f["away_goals"]
    return {r: per[r] for r in sorted(per)}


def most_goals_round(season):
    per = goals_per_round(season)
    if not per:
        return None
    best = max(per.values())
    for r, goals in per.items():
        if goals == best:
            return r, goals
