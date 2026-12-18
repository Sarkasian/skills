"""Round-robin fixtures by the circle method."""


def round_robin(ids):
    ids = list(ids)
    if len(ids) < 2:
        raise ValueError("a round robin needs at least two teams")
    if len(set(ids)) != len(ids):
        raise ValueError("a team is listed twice")
    if len(ids) % 2:
        ids.append(None)
    n = len(ids)
    first, others = ids[0], ids[1:]
    rounds = []
    for r in range(n - 1):
        rotated = others[len(others) - r:] + others[:len(others) - r]
        order = [first] + rotated
        pairs = [(order[i], order[n - 1 - i]) for i in range(n // 2)]
        rounds.append([(a, b) for a, b in pairs if a is not None and b is not None])
    return rounds


def double_round_robin(ids):
    rounds = round_robin(ids)
    return rounds + [[(b, a) for a, b in pairs] for pairs in rounds]


def make_fixtures(season, double=False):
    if season["fixtures"]:
        raise ValueError("the draw has been made")
    ids = sorted(season["teams"])
    if len(ids) < 2:
        raise ValueError("a draw needs at least two teams")
    rounds = double_round_robin(ids) if double else round_robin(ids)
    for number, pairs in enumerate(rounds, 1):
        for home, away in pairs:
            season["fixtures"].append({"round": number, "home": home, "away": away, "home_goals": None, "away_goals": None,
                                       "status": "scheduled", "forfeit_by": None})
    return len(season["fixtures"])
