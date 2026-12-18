"""SUM and friends over a flat list of values."""

NAMES = ("SUM", "COUNT", "COUNTA", "AVERAGE", "MIN", "MAX", "PRODUCT")


def aggregate(name, values):
    if name not in NAMES:
        return ("#NAME?",)
    for v in values:
        if isinstance(v, tuple):
            return v
    numbers = [v for v in values if isinstance(v, float)]
    if name == "SUM":
        return float(sum(numbers))
    if name == "COUNT":
        return float(len(numbers))
    if name == "COUNTA":
        return float(sum(1 for v in values if v is not None))
    if name == "AVERAGE":
        if not numbers:
            return ("#DIV/0!",)
        return sum(numbers) / len(numbers)
    if name == "MIN":
        return min(numbers) if numbers else 0.0
    if name == "MAX":
        return max(numbers) if numbers else 0.0
    product = 1.0
    for n in numbers:
        product *= n
    return product if numbers else 0.0
