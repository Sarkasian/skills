"""IF and the other logical functions."""

VALUE_ERROR = ("#VALUE!",)
COUNTS = {"IF": (2, 3), "AND": (1, None), "OR": (1, None), "NOT": (1, 1),
          "ISERROR": (1, 1), "ISBLANK": (1, 1), "ISNUMBER": (1, 1), "ISTEXT": (1, 1)}


def truth(v):
    """True, False, or an error value."""
    if isinstance(v, tuple):
        return v
    if v is None:
        return False
    if isinstance(v, float):
        return v != 0
    if v.upper() == "TRUE":
        return True
    if v.upper() == "FALSE":
        return False
    return VALUE_ERROR


def _flag(b):
    return 1.0 if b else 0.0


def logic(name, args):
    if name not in COUNTS:
        return ("#NAME?",)
    low, high = COUNTS[name]
    if len(args) < low or (high is not None and len(args) > high):
        return VALUE_ERROR
    if name == "IF":
        t = truth(args[0])
        if isinstance(t, tuple):
            return t
        if t:
            return args[1]
        return args[2] if len(args) == 3 else 0.0
    if name == "ISERROR":
        return _flag(isinstance(args[0], tuple))
    if name == "ISBLANK":
        return _flag(args[0] is None)
    if name == "ISNUMBER":
        return _flag(isinstance(args[0], float))
    if name == "ISTEXT":
        return _flag(isinstance(args[0], str))
    truths = []
    for v in args:
        t = truth(v)
        if isinstance(t, tuple):
            return t
        truths.append(t)
    if name == "NOT":
        return _flag(not truths[0])
    if name == "AND":
        return _flag(all(truths))
    return _flag(any(truths))
