"""Home and away balance."""


def home_counts(fixtures):
    counts = {}
    for f in fixtures:
        home, away = counts.setdefault(f["home"], [0, 0]), counts.setdefault(f["away"], [0, 0])
        home[0] += 1
        away[1] += 1
    return {team: (h, a) for team, (h, a) in sorted(counts.items())}


def imbalance(fixtures):
    return max((abs(h - a) for h, a in home_counts(fixtures).values()), default=0)


def balance(fixtures):
    lean = {}
    swaps = 0
    for f in fixtures:
        home, away = f["home"], f["away"]
        if f["status"] == "scheduled" and lean.get(home, 0) > lean.get(away, 0):
            f["home"], f["away"] = away, home
            home, away = away, home
            swaps += 1
        lean[home] = lean.get(home, 0) + 1
        lean[away] = lean.get(away, 0) - 1
    return swaps
