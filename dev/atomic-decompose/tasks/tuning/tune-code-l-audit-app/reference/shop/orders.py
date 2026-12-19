"""Order lookup."""


def find_order(conn, order_id):
    """The row (id, customer, amount_cents) of the order with that id, or None."""
    sql = "SELECT id, customer, amount_cents FROM orders WHERE id = ?"
    return conn.execute(sql, (order_id,)).fetchone()
