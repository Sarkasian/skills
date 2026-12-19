"""Customer spend reports."""


def top_customers(orders, n=3):
    """The n customers with the largest total spend, as (customer, total) pairs, largest first."""
    totals = {}
    for customer, cents in orders:
        totals[customer] = totals.get(customer, 0) + cents
    ranked = sorted(totals.items(), key=lambda item: (item[1], item[0]), reverse=True)
    return ranked[:n]
