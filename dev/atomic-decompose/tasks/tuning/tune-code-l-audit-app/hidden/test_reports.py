"""Part `reports`: `top_customers`. The defect: customers with the same total come in reverse alphabetical order."""
import unittest

from shop.reports import top_customers


class TopCustomers(unittest.TestCase):
    def test_largest_total_first(self):
        orders = [("ann", 100), ("bo", 50), ("ann", 25), ("cy", 200), ("bo", 10)]
        self.assertEqual(top_customers(orders), [("cy", 200), ("ann", 125), ("bo", 60)])
        self.assertEqual(top_customers(orders, 1), [("cy", 200)])
        self.assertEqual(top_customers(orders, 2), [("cy", 200), ("ann", 125)])

    def test_fewer_customers_than_n(self):
        self.assertEqual(top_customers([("ann", 5)], 3), [("ann", 5)])
        self.assertEqual(top_customers([], 3), [])

    def test_ties_in_alphabetical_order(self):
        self.assertEqual(top_customers([("bo", 100), ("ann", 100), ("cy", 50)], 2), [("ann", 100), ("bo", 100)])
        self.assertEqual(top_customers([("zed", 10), ("amy", 10), ("kim", 10)]), [("amy", 10), ("kim", 10), ("zed", 10)])
        self.assertEqual(top_customers([("zed", 10), ("amy", 10), ("kim", 10)], 1), [("amy", 10)])


if __name__ == "__main__":
    unittest.main()
