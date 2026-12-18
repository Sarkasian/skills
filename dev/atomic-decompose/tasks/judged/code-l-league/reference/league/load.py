"""Loading the season from JSON and importing results from CSV."""
import csv
import json
import os

FIXTURE_KEYS = {"round", "home", "away", "home_goals", "away_goals", "status", "forfeit_by"}
STATUSES = ("scheduled", "played", "postponed", "forfeit")
RESULTS_HEADER = ["round", "home", "away", "home_goals", "away_goals"]


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _check_fixture(f, teams, path):
    if not isinstance(f, dict) or set(f) != FIXTURE_KEYS:
        raise ValueError(f"{path}: a fixture must be an object with the keys {', '.join(sorted(FIXTURE_KEYS))}")
    if not _is_int(f["round"]) or f["round"] < 1:
        raise ValueError(f"{path}: round must be an integer of 1 or more")
    if f["home"] not in teams or f["away"] not in teams or f["home"] == f["away"]:
        raise ValueError(f"{path}: a fixture names two different known teams")
    if f["status"] not in STATUSES:
        raise ValueError(f"{path}: unknown status {f['status']!r}")
    for key in ("home_goals", "away_goals"):
        if f[key] is not None and (not _is_int(f[key]) or f[key] < 0):
            raise ValueError(f"{path}: {key} must be null or an integer of 0 or more")
    if f["forfeit_by"] is not None and f["forfeit_by"] not in (f["home"], f["away"]):
        raise ValueError(f"{path}: forfeit_by must be null or one of the two teams")


def load(path):
    with open(path, encoding="utf-8") as fh:
        try:
            season = json.load(fh)
        except ValueError as e:
            raise ValueError(f"{path} is not valid JSON: {e}")
    if not isinstance(season, dict) or set(season) != {"teams", "fixtures"}:
        raise ValueError(f"{path} must hold one object with the keys teams and fixtures")
    if not isinstance(season["teams"], dict) or not isinstance(season["fixtures"], list):
        raise ValueError(f"{path}: teams must be an object and fixtures a list")
    for team_id, team in season["teams"].items():
        if not isinstance(team, dict) or team.get("id") != team_id or not isinstance(team.get("name"), str):
            raise ValueError(f"{path}: team {team_id!r} must be an object with its id and a name")
    for f in season["fixtures"]:
        _check_fixture(f, season["teams"], path)
    return season


def load_or_new(path):
    if not os.path.exists(path):
        return {"teams": {}, "fixtures": []}
    return load(path)


def import_results_csv(season, path):
    count = 0
    with open(path, encoding="utf-8", newline="") as fh:
        rows = csv.reader(fh)
        if next(rows, None) != RESULTS_HEADER:
            raise ValueError(f"{path}: the header must be {','.join(RESULTS_HEADER)}")
        for row in rows:
            if not row:
                continue
            if len(row) != 5:
                raise ValueError(f"{path}: a row has {len(row)} fields, not 5")
            round_no, home, away, hg, ag = (field.strip() for field in row)
            if not (round_no.isdigit() and hg.isdigit() and ag.isdigit()):
                raise ValueError(f"{path}: round and goals must be whole numbers")
            for f in season["fixtures"]:
                if f["round"] == int(round_no) and f["home"] == home and f["away"] == away:
                    break
            else:
                raise KeyError((int(round_no), home, away))
            if f["status"] == "forfeit":
                raise ValueError(f"{path}: fixture {round_no} {home} {away} is a forfeit")
            f["home_goals"], f["away_goals"], f["status"] = int(hg), int(ag), "played"
            count += 1
    return count
