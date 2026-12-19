from pkg.cart import cart_total
from pkg.invoice import invoice_total


def summary(cart, lines):
    """Two lines: the cart total with tax, then the invoice total."""
    return f"cart: {cart_total(cart):.2f}\ninvoice: {invoice_total(lines):.2f}\n"
