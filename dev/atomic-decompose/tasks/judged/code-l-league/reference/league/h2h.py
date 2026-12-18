"""Head-to-head records between a group of teams."""


def _results(fixtures):
    return [f for f in fixtures if f["status"] in ("played", "forfeit")]


def record_between(fixtures, a, b):
    a_wins = draws = b_wins = 0
    for f in _results(fixtures):
        if {f["home"], f["away"]} != {a, b}:
            continue
        a_goals = f["home_goals"] if f["home"] == a else f["away_goals"]
        b_goals = f["away_goals"] if f["home"] == a else f["home_goals"]
        if a_goals > b_goals:
            a_wins += 1
        elif a_goals < b_goals:
            b_wins += 1
        else:
            draws += 1
    return a_wins, draws, b_wins


def head_to_head(fixtures, teams):
    teams = set(teams)
    rows = {t: {"team": t, "name": t, "played": 0, "won": 0, "drawn": 0, "lost": 0, "for": 0, "against": 0, "diff": 0, "points": 0}
            for t in teams}
    for f in _results(fixtures):
        if f["home"] not in teams or f["away"] not in teams:
            continue
        for team, gf, ga in ((f["home"], f["home_goals"], f["away_goals"]), (f["away"], f["away_goals"], f["home_goals"])):
            row = rows[team]
            row["played"] += 1
            row["for"] += gf
            row["against"] += ga
            row["diff"] = row["for"] - row["against"]
            if gf > ga:
                row["won"] += 1
                row["points"] += 3
            elif gf < ga:
                row["lost"] += 1
            else:
                row["drawn"] += 1
                row["points"] += 1
    return [rows[t] for t in sorted(teams)]


def break_tie(fixtures, teams, criteria=("points", "diff", "for")):
    rows = head_to_head(fixtures, teams)
    rows.sort(key=lambda row: tuple(-row[c] for c in criteria) + (row["team"],))
    return [row["team"] for row in rows]
