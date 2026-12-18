"""Text functions."""

VALUE_ERROR = ("#VALUE!",)
COUNTS = {"LEN": (1, 1), "UPPER": (1, 1), "LOWER": (1, 1), "TRIM": (1, 1), "LEFT": (1, 2), "RIGHT": (1, 2),
          "MID": (3, 3), "CONCAT": (0, None), "REPT": (2, 2)}


def _text(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    return v


def _count(v, low):
    """A whole number of at least `low`, as int, or None when the value is not one."""
    if v is None:
        n = 0.0
    elif isinstance(v, float):
        n = v
    else:
        try:
            n = float(v.strip())
        except ValueError:
            return None
    if not n.is_integer() or n < low:
        return None
    return int(n)


def text_function(name, args):
    if name not in COUNTS:
        return ("#NAME?",)
    low, high = COUNTS[name]
    if len(args) < low or (high is not None and len(args) > high):
        return VALUE_ERROR
    for v in args:
        if isinstance(v, tuple):
            return v
    if name == "CONCAT":
        return "".join(_text(v) for v in args)
    t = _text(args[0])
    if name == "LEN":
        return float(len(t))
    if name == "UPPER":
        return t.upper()
    if name == "LOWER":
        return t.lower()
    if name == "TRIM":
        return " ".join(t.split())
    if name in ("LEFT", "RIGHT"):
        n = _count(args[1], 0) if len(args) == 2 else 1
        if n is None:
            return VALUE_ERROR
        return t[:n] if name == "LEFT" else (t[-n:] if n else "")
    if name == "MID":
        start, n = _count(args[1], 1), _count(args[2], 0)
        if start is None or n is None:
            return VALUE_ERROR
        return t[start - 1:start - 1 + n]
    n = _count(args[1], 0)
    return VALUE_ERROR if n is None else t * n
