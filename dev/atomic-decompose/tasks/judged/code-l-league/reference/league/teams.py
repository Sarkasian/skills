"""Teams: the empty season, teams added, renamed, removed and listed."""


def new_season():
    return {"teams": {}, "fixtures": []}


def _check_name(name):
    name = name.strip()
    if not name:
        raise ValueError("the name must not be empty")
    return name


def add_team(season, team_id, name):
    if not isinstance(team_id, str) or not team_id or any(c.isspace() for c in team_id):
        raise ValueError("a team id is a non-empty string without whitespace")
    if team_id in season["teams"]:
        raise ValueError(f"team {team_id} exists")
    if season["fixtures"]:
        raise ValueError("the draw has been made: no team can be added")
    team = {"id": team_id, "name": _check_name(name)}
    season["teams"][team_id] = team
    return team


def rename_team(season, team_id, name):
    if team_id not in season["teams"]:
        raise KeyError(team_id)
    season["teams"][team_id]["name"] = _check_name(name)
    return season["teams"][team_id]


def remove_team(season, team_id):
    if team_id not in season["teams"]:
        raise KeyError(team_id)
    if season["fixtures"]:
        raise ValueError("the draw has been made: no team can be removed")
    del season["teams"][team_id]


def team_ids(season):
    return sorted(season["teams"])
