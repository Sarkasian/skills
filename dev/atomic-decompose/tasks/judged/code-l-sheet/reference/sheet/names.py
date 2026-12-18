"""Cell names: A1 <-> (column, row)."""
import re

NAME = re.compile(r"^([A-Za-z]{1,3})([1-9][0-9]*)$")


def column_number(letters):
    if not isinstance(letters, str) or not letters or not all("A" <= c <= "Z" for c in letters.upper()):
        raise ValueError(f"not column letters: {letters!r}")
    number = 0
    for c in letters.upper():
        number = number * 26 + (ord(c) - ord("A") + 1)
    return number


def column_letters(number):
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        raise ValueError(f"not a column number: {number!r}")
    letters = ""
    while number:
        number, rest = divmod(number - 1, 26)
        letters = chr(ord("A") + rest) + letters
    return letters


def parse_name(text):
    m = NAME.match(text) if isinstance(text, str) else None
    if not m:
        raise ValueError(f"not a cell name: {text!r}")
    return column_number(m.group(1)), int(m.group(2))


def make_name(col, row):
    if not isinstance(row, int) or isinstance(row, bool) or row < 1:
        raise ValueError(f"not a row number: {row!r}")
    return f"{column_letters(col)}{row}"


def is_name(text):
    return isinstance(text, str) and NAME.match(text) is not None
