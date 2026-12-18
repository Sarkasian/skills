"""The command line: python3 -m league --file FILE COMMAND [ARGS]."""
import argparse
import sys

from .balance import balance
from .fixtures import make_fixtures
from .forfeits import forfeit
from .form import form
from .load import load_or_new
from .postpone import postpone
from .results import record_result
from .save import save
from .stats import summary
from .table import render, rows
from .teams import add_team

CHANGES = {"add-team", "draw", "result", "postpone", "forfeit"}


def _parser():
    parser = argparse.ArgumentParser(prog="python3 -m league", description="A league scheduler and table.")
    parser.add_argument("--file", required=True, metavar="FILE")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("add-team")
    p.add_argument("id"), p.add_argument("name")
    sub.add_parser("draw").add_argument("--double", action="store_true")
    p = sub.add_parser("result")
    p.add_argument("round", type=int), p.add_argument("home"), p.add_argument("away")
    p.add_argument("home_goals", type=int), p.add_argument("away_goals", type=int)
    p = sub.add_parser("postpone")
    p.add_argument("round", type=int), p.add_argument("home"), p.add_argument("away")
    p = sub.add_parser("forfeit")
    p.add_argument("round", type=int), p.add_argument("home"), p.add_argument("away"), p.add_argument("by")
    sub.add_parser("table")
    sub.add_parser("form").add_argument("team")
    sub.add_parser("summary")
    return parser


def _run(args, season, out):
    if args.command == "add-team":
        add_team(season, args.id, args.name)
        out.append(f"added team {args.id}")
    elif args.command == "draw":
        count = make_fixtures(season, double=args.double)
        balance(season["fixtures"])
        out.append(f"drew {count} fixtures in {max(f['round'] for f in season['fixtures'])} rounds")
    elif args.command == "result":
        record_result(season, args.round, args.home, args.away, args.home_goals, args.away_goals)
        out.append(f"recorded {args.home} {args.home_goals}-{args.away_goals} {args.away}")
    elif args.command == "postpone":
        postpone(season, args.round, args.home, args.away)
        out.append(f"postponed {args.home} v {args.away}")
    elif args.command == "forfeit":
        forfeit(season, args.round, args.home, args.away, args.by)
        out.append(f"forfeit by {args.by}")
    elif args.command == "table":
        out.append(render(rows(season)).rstrip("\n"))
    elif args.command == "form":
        if args.team not in season["teams"]:
            raise KeyError(args.team)
        out.append(form(season["fixtures"], args.team) or "no results")
    elif args.command == "summary":
        out.extend(f"{key}: {value}" for key, value in summary(season).items())


def main(argv=None):
    args = _parser().parse_args(argv)
    out = []
    try:
        season = load_or_new(args.file)
        _run(args, season, out)
        if args.command in CHANGES:
            save(season, args.file)
    except KeyError as e:
        print(f"error: unknown {e.args[0]}", file=sys.stderr)
        return 1
    except (ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    for line in out:
        print(line)
    return 0
