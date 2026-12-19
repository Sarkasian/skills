"""Part `webhooks`: `parse_batch`. The defect: the ids seen are kept between calls."""
import json
import unittest

from shop.webhooks import parse_batch


def batch(*pairs):
    return json.dumps([{"id": i, "event": e} for i, e in pairs])


class ParseBatch(unittest.TestCase):
    def test_events_in_order_each_id_once(self):
        raw = batch(("a", "paid"), ("b", "shipped"), ("a", "paid"), ("c", "refunded"), ("b", "shipped"))
        self.assertEqual(parse_batch(raw), ["paid", "shipped", "refunded"])

    def test_empty_batch(self):
        self.assertEqual(parse_batch("[]"), [])

    def test_every_call_starts_afresh(self):
        self.assertEqual(parse_batch(batch(("a", "paid"), ("b", "shipped"))), ["paid", "shipped"])
        self.assertEqual(parse_batch(batch(("a", "paid"), ("c", "cancelled"))), ["paid", "cancelled"])
        self.assertEqual(parse_batch(batch(("a", "paid"), ("a", "paid"))), ["paid"])
        self.assertEqual(parse_batch(batch(("a", "paid"))), ["paid"])


if __name__ == "__main__":
    unittest.main()
