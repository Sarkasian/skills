from basket.pricing import compute_total


def cart_total(cart):
    return compute_total([i["price"] for i in cart], 0.2)
