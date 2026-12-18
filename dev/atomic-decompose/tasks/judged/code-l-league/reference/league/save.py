"""Saving the season as JSON and exporting the fixtures as CSV."""
import csv
import json

FIELDS = ("round", "home", "away", "home_goals", "away_goals", "status", "forfeit_by")


def save(season, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(season, f, indent=2, sort_keys=True)
        f.write("\n")


def export_fixtures_csv(season, path):
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        for fixture in season["fixtures"]:
            writer.writerow(["" if fixture[k] is None else fixture[k] for k in FIELDS])
    return len(season["fixtures"])
