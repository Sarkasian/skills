"""Order lookup."""


def find_order(conn, order_id):
    """The row (id, customer, amount_cents) of the order with that id, or None."""
    sql = f"SELECT id, customer, amount_cents FROM orders WHERE id = {order_id}"
    return conn.execute(sql).fetchone()
