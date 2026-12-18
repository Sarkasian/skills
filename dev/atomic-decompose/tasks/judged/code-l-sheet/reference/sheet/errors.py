"""Error values, and the conversions between kinds of value."""

CODES = ("#DIV/0!", "#VALUE!", "#NAME?", "#CYCLE!", "#PARSE!")


def error(code):
    if code not in CODES:
        raise ValueError(f"unknown error code {code!r}")
    return (code,)


def is_error(value):
    return isinstance(value, tuple)


def code_of(value):
    if not is_error(value):
        raise ValueError("not an error value")
    return value[0]


def first_error(values):
    for v in values:
        if is_error(v):
            return v
    return None


def to_number(value):
    if is_error(value):
        return value
    if value is None:
        return 0.0
    if isinstance(value, float):
        return value
    try:
        return float(value.strip())
    except ValueError:
        return ("#VALUE!",)


def to_text(value):
    if is_error(value):
        return value
    if value is None:
        return ""
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else repr(value)
    return value


def format_value(value):
    if is_error(value):
        return value[0]
    return to_text(value)


def parse_literal(text):
    if text == "":
        return None
    try:
        return float(text.strip())
    except ValueError:
        return text
