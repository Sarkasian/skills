from basket.pricing import compute_total


def apply_discount(prices, percent):
    """Each price reduced by percent, rounded to cents."""
    if not 0 <= percent <= 100:
        raise ValueError("percent must be from 0 to 100")
    return [round(p * (1 - percent / 100), 2) for p in prices]


def discounted_total(prices, percent, tax_rate):
    return compute_total(apply_discount(prices, percent), tax_rate)
