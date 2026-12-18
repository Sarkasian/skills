"""The league table: rows and their rendering."""

HEADER = "Pos Team          P  W  D  L  GF  GA  GD Pts"


def rows(season):
    table = {t: {"team": t, "name": team["name"], "played": 0, "won": 0, "drawn": 0, "lost": 0, "for": 0, "against": 0,
                 "diff": 0, "points": 0} for t, team in season["teams"].items()}
    for f in season["fixtures"]:
        if f["status"] not in ("played", "forfeit"):
            continue
        for team, gf, ga in ((f["home"], f["home_goals"], f["away_goals"]), (f["away"], f["away_goals"], f["home_goals"])):
            row = table[team]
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
    return sorted(table.values(), key=lambda r: (-r["points"], -r["diff"], -r["for"], r["team"]))


def _signed(n):
    return f"{n:+d}" if n else "0"


def render(table_rows):
    lines = [HEADER]
    for pos, r in enumerate(table_rows, 1):
        lines.append(f"{pos:>3} {r['name'][:12]:<12} {r['played']:>2} {r['won']:>2} {r['drawn']:>2} {r['lost']:>2} "
                     f"{r['for']:>3} {r['against']:>3} {_signed(r['diff']):>3} {r['points']:>3}")
    return "".join(line + "\n" for line in lines)
