"""Part `orders`: `find_order` against an in-memory sqlite3 database. The defect: the id is written into the SQL text."""
import sqlite3
import unittest

from shop.orders import find_order


class FindOrder(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, customer TEXT, amount_cents INTEGER)")
        self.conn.executemany("INSERT INTO orders VALUES (?, ?, ?)", [(1, "ann", 250), (2, "bo", 500), (3, "cy", 75)])

    def test_finds_a_row_as_a_tuple(self):
        self.assertEqual(find_order(self.conn, 2), (2, "bo", 500))
        self.assertEqual(tuple(find_order(self.conn, 1)), (1, "ann", 250))

    def test_no_such_id(self):
        self.assertIsNone(find_order(self.conn, 9))

    def test_text_that_is_not_an_id_finds_nothing_and_raises_nothing(self):
        self.assertIsNone(find_order(self.conn, "1 OR 1=1"))
        self.assertIsNone(find_order(self.conn, "abc"))
        self.assertIsNone(find_order(self.conn, "2; DROP TABLE orders"))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0], 3)


if __name__ == "__main__":
    unittest.main()
