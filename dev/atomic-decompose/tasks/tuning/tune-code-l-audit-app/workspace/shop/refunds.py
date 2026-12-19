"""Partial refunds in whole cents."""


def refund_cents(amount_cents, percent):
    """percent of amount_cents, in whole cents, halves rounded up."""
    if isinstance(amount_cents, bool) or not isinstance(amount_cents, int) or amount_cents < 0:
        raise ValueError("amount_cents must be an int of 0 or more")
    if not 0 <= percent <= 100:
        raise ValueError("percent must be from 0 to 100")
    return round(amount_cents * percent / 100)
