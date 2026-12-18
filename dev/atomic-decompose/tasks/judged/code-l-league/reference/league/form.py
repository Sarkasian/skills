"""Form: a team's recent results as letters."""


def team_results(fixtures, team):
    own = [f for f in fixtures if f["status"] in ("played", "forfeit") and team in (f["home"], f["away"])]
    return sorted(own, key=lambda f: f["round"])


def _letter(fixture, team):
    gf = fixture["home_goals"] if fixture["home"] == team else fixture["away_goals"]
    ga = fixture["away_goals"] if fixture["home"] == team else fixture["home_goals"]
    return "W" if gf > ga else "L" if gf < ga else "D"


def letters(fixtures, team):
    return "".join(_letter(f, team) for f in team_results(fixtures, team))


def form(fixtures, team, n=5):
    if n < 1:
        raise ValueError("n must be 1 or more")
    return letters(fixtures, team)[-n:]


def streak(fixtures, team):
    text = letters(fixtures, team)
    if not text:
        return "", 0
    last, length = text[-1], 0
    for c in reversed(text):
        if c != last:
            break
        length += 1
    return last, length


def longest_run(fixtures, team, kinds):
    best = current = 0
    for c in letters(fixtures, team):
        current = current + 1 if c in kinds else 0
        best = max(best, current)
    return best
