"""Operators on values: negation, arithmetic, concatenation, comparison."""

VALUE_ERROR = ("#VALUE!",)
DIV_ZERO = ("#DIV/0!",)


def _is_error(v):
    return isinstance(v, tuple)


def _number(v):
    if v is None:
        return 0.0
    if isinstance(v, float):
        return v
    try:
        return float(v.strip())
    except ValueError:
        return VALUE_ERROR


def _text(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return v


def negate(v):
    if _is_error(v):
        return v
    n = _number(v)
    return n if _is_error(n) else -n


def _compare(op, a, b):
    if isinstance(a, str) or isinstance(b, str):
        if isinstance(a, str) and isinstance(b, str):
            a, b = a.lower(), b.lower()
        elif isinstance(a, str):
            a, b = 1, 0  # a text is greater than any number
        else:
            a, b = 0, 1
    else:
        a, b = _number(a), _number(b)
    result = {"=": a == b, "<>": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
    return 1.0 if result else 0.0


def binary(op, a, b):
    if _is_error(a):
        return a
    if _is_error(b):
        return b
    if op == "&":
        return _text(a) + _text(b)
    if op in ("=", "<>", "<", "<=", ">", ">="):
        return _compare(op, a, b)
    if op not in ("+", "-", "*", "/", "^"):
        raise ValueError(f"unknown operator {op!r}")
    na, nb = _number(a), _number(b)
    if _is_error(na):
        return na
    if _is_error(nb):
        return nb
    if op == "+":
        return na + nb
    if op == "-":
        return na - nb
    if op == "*":
        return na * nb
    if op == "/":
        return DIV_ZERO if nb == 0 else na / nb
    try:
        result = na ** nb
    except (OverflowError, ZeroDivisionError):
        return VALUE_ERROR
    if isinstance(result, complex):
        return VALUE_ERROR
    return float(result)
