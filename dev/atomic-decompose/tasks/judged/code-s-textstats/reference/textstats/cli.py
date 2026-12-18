"""The command line: python3 -m textstats [--json] [--top N] FILE."""
import argparse
import json
import sys

from .counts import count_text
from .words import top_words


def _count_arg(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("--top takes an integer of 0 or more")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m textstats", description="Statistics of a text file.")
    parser.add_argument("--json", action="store_true", help="print one JSON object instead of plain lines")
    parser.add_argument("--top", type=_count_arg, default=5, metavar="N", help="how many most common words to list")
    parser.add_argument("file", metavar="FILE")
    args = parser.parse_args(argv)
    try:
        with open(args.file, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        print(f"error: cannot read {args.file}", file=sys.stderr)
        return 1
    counts = count_text(text)
    top = top_words(text, args.top)
    if args.json:
        print(json.dumps({**counts, "top_words": [[word, count] for word, count in top]}))
    else:
        for key in ("lines", "words", "characters"):
            print(f"{key}: {counts[key]}")
        print("top words:")
        for word, count in top:
            print(f"{word} {count}")
    return 0
