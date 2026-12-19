"""The currency a request asks for."""

ALLOWED = {"EUR", "USD", "GBP"}


def currency_code(args):
    """The requested currency code, upper-cased; the shop's own currency when none is given."""
    code = args.get("code", "USD").upper()
    if code not in ALLOWED:
        raise ValueError(f"unsupported currency: {code}")
    return code
