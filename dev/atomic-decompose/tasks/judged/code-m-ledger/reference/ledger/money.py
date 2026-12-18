"""Rounding, formatting and splitting money."""
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def round_money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def format_money(value):
    amount = round_money(value)
    if amount == 0:
        amount = abs(amount)
    return f"{amount:,.2f}"


def split_evenly(total, n):
    if n < 1:
        raise ValueError("n must be 1 or more")
    amount = round_money(total)
    cents = int(amount * 100)
    base, extra = divmod(abs(cents), n)
    sign = -1 if cents < 0 else 1
    shares = [sign * (base + 1) for _ in range(extra)] + [sign * base for _ in range(n - extra)]
    shares.sort(reverse=True)
    return [(Decimal(share) / 100).quantize(CENT) for share in shares]
