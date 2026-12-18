"""Goals: for and against, difference, the biggest win, clean sheets."""


def _results(fixtures):
    return [f for f in fixtures if f["status"] in ("played", "forfeit")]


def _teams(fixtures):
    return sorted({f["home"] for f in fixtures} | {f["away"] for f in fixtures})


def goals_for_against(fixtures):
    totals = {team: [0, 0] for team in _teams(fixtures)}
    for f in _results(fixtures):
        totals[f["home"]][0] += f["home_goals"]
        totals[f["home"]][1] += f["away_goals"]
        totals[f["away"]][0] += f["away_goals"]
        totals[f["away"]][1] += f["home_goals"]
    return {team: (gf, ga) for team, (gf, ga) in totals.items()}


def goal_difference(fixtures):
    return {team: gf - ga for team, (gf, ga) in goals_for_against(fixtures).items()}


def biggest_win(fixtures):
    best, margin = None, 0
    for f in _results(fixtures):
        if abs(f["home_goals"] - f["away_goals"]) > margin:
            best, margin = f, abs(f["home_goals"] - f["away_goals"])
    return best


def clean_sheets(fixtures):
    counts = {team: 0 for team in _teams(fixtures)}
    for f in _results(fixtures):
        if f["away_goals"] == 0:
            counts[f["home"]] += 1
        if f["home_goals"] == 0:
            counts[f["away"]] += 1
    return counts
