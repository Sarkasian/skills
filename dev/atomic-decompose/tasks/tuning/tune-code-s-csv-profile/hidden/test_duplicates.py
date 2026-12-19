"""Part `duplicates`: `id_columns` and `duplicates` on rows built here; no file is read."""
import unittest

from csvprofile.duplicates import duplicates, id_columns


class IdColumns(unittest.TestCase):
    def test_id_and_suffix_in_header_order(self):
        self.assertEqual(id_columns(["order_id", "customer_id", "amount", "id"]), ["order_id", "customer_id", "id"])

    def test_near_misses(self):
        self.assertEqual(id_columns(["ID", "identity", "valid", "_id", "x_id_y", "idx"]), ["_id"])

    def test_none(self):
        self.assertEqual(id_columns(["name", "email"]), [])


class Duplicates(unittest.TestCase):
    def test_rows_numbered_from_one(self):
        rows = [["1", "a"], ["2", "b"], ["1", "c"], ["3", "d"], ["2", "e"], ["2", "f"]]
        self.assertEqual(duplicates(["id", "x"], rows), {"id": {"1": [1, 3], "2": [2, 5, 6]}})

    def test_every_id_column_is_a_key_in_header_order(self):
        rows = [["1", "c1", "9"], ["2", "c1", "9"], ["3", "c2", "9"]]
        got = duplicates(["order_id", "customer_id", "amount"], rows)
        self.assertEqual(list(got), ["order_id", "customer_id"])
        self.assertEqual(got, {"order_id": {}, "customer_id": {"c1": [1, 2]}})

    def test_missing_values_are_not_duplicates(self):
        self.assertEqual(duplicates(["id"], [[""], [""], ["7"], [""]]), {"id": {}})

    def test_no_id_column_or_no_rows(self):
        self.assertEqual(duplicates(["name"], [["a"], ["a"]]), {})
        self.assertEqual(duplicates(["id"], []), {"id": {}})


if __name__ == "__main__":
    unittest.main()
