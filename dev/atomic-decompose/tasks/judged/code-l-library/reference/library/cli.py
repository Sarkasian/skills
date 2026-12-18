"""The command line: python3 -m library --file FILE --today DATE COMMAND [ARGS]."""
import argparse
import datetime
import sys

from .books import add_book
from .due import due_date
from .fines import charge, fine_for, format_cents, pay
from .history import record
from .limits import can_borrow
from .load import load_or_new
from .loans import lend
from .members import add_member
from .reports import member_statement, overdue_report, summary
from .reservations import reserve
from .returns import return_book
from .save import save
from .search import search_books

CHANGES = {"add-book", "add-member", "lend", "return", "pay", "reserve"}


def _date_arg(value):
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError("a date YYYY-MM-DD")
    if len(value) != 10:
        raise argparse.ArgumentTypeError("a date YYYY-MM-DD")
    return value


def _parser():
    parser = argparse.ArgumentParser(prog="python3 -m library", description="A small library lending system.")
    parser.add_argument("--file", required=True, metavar="FILE")
    parser.add_argument("--today", required=True, type=_date_arg, metavar="DATE")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("add-book")
    p.add_argument("id"), p.add_argument("title"), p.add_argument("author"), p.add_argument("year", type=int)
    p.add_argument("copies", nargs="?", type=int, default=1)
    p = sub.add_parser("add-member")
    p.add_argument("id"), p.add_argument("name")
    for name in ("lend", "return", "reserve"):
        p = sub.add_parser(name)
        p.add_argument("book"), p.add_argument("member")
    p = sub.add_parser("pay")
    p.add_argument("member"), p.add_argument("cents", type=int)
    sub.add_parser("search").add_argument("text")
    sub.add_parser("summary")
    sub.add_parser("overdue")
    sub.add_parser("statement").add_argument("member")
    return parser


def _run(args, state, today, out):
    if args.command == "add-book":
        add_book(state, args.id, args.title, args.author, args.year, args.copies)
        out.append(f"added book {args.id}")
    elif args.command == "add-member":
        add_member(state, args.id, args.name, today)
        out.append(f"added member {args.id}")
    elif args.command == "lend":
        reason = can_borrow(state, args.member, today)
        if reason is not None:
            raise ValueError(reason)
        loan = lend(state, args.book, args.member, today, due_date(today))
        record(state, today, "lend", args.book, args.member)
        out.append(f"lent {args.book} to {args.member}, due {loan['due']}")
    elif args.command == "return":
        loan = return_book(state, args.book, args.member, today)
        record(state, today, "return", args.book, args.member)
        out.append(f"returned {args.book} from {args.member}")
        fine = fine_for(loan, today)
        if fine:
            charge(state, args.member, fine)
            record(state, today, "fine", args.book, args.member)
            out.append(f"fine {format_cents(fine)}")
    elif args.command == "pay":
        left = pay(state, args.member, args.cents)
        record(state, today, "payment", None, args.member)
        out.append(f"{args.member} owes {format_cents(left)}")
    elif args.command == "reserve":
        position = reserve(state, args.book, args.member, today)
        record(state, today, "reserve", args.book, args.member)
        out.append(f"reserved {args.book} for {args.member}, position {position}")
    elif args.command == "search":
        found = search_books(state, args.text)
        out.extend(f"{b['id']}: {b['title']} by {b['author']} ({b['year']})" for b in found)
        if not found:
            out.append("no books found")
    elif args.command == "summary":
        out.append(summary(state, today).rstrip("\n"))
    elif args.command == "overdue":
        out.append(overdue_report(state, today).rstrip("\n"))
    elif args.command == "statement":
        out.append(member_statement(state, args.member, today).rstrip("\n"))


def main(argv=None):
    args = _parser().parse_args(argv)
    out = []
    try:
        state = load_or_new(args.file)
        _run(args, state, args.today, out)
        if args.command in CHANGES:
            save(state, args.file)
    except KeyError as e:
        print(f"error: unknown {e.args[0]}", file=sys.stderr)
        return 1
    except (ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    for line in out:
        print(line)
    return 0
