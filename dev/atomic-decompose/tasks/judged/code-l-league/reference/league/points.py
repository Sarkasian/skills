"""Points from results."""


def _teams(fixtures):
    teams = set()
    for f in fixtures:
        teams.add(f["home"])
        teams.add(f["away"])
    return sorted(teams)


def match_points(fixture, win=3, draw=1):
    if fixture["status"] not in ("played", "forfeit"):
        raise ValueError("the fixture has no result")
    hg, ag = fixture["home_goals"], fixture["away_goals"]
    if hg > ag:
        return win, 0
    if hg < ag:
        return 0, win
    return draw, draw


def points_table(fixtures, win=3, draw=1):
    table = {team: 0 for team in _teams(fixtures)}
    for f in fixtures:
        if f["status"] in ("played", "forfeit"):
            hp, ap = match_points(f, win, draw)
            table[f["home"]] += hp
            table[f["away"]] += ap
    return table


def wins_draws_losses(fixtures):
    record = {team: [0, 0, 0] for team in _teams(fixtures)}
    for f in fixtures:
        if f["status"] not in ("played", "forfeit"):
            continue
        hg, ag = f["home_goals"], f["away_goals"]
        if hg > ag:
            record[f["home"]][0] += 1
            record[f["away"]][2] += 1
        elif hg < ag:
            record[f["away"]][0] += 1
            record[f["home"]][2] += 1
        else:
            record[f["home"]][1] += 1
            record[f["away"]][1] += 1
    return {team: tuple(r) for team, r in record.items()}
