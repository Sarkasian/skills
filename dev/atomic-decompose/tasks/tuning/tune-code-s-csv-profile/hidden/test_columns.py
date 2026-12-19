"""Part `columns`: `read_table` on small files written here and on `data/`, and `profile_columns` on rows built here."""
import os
import tempfile
import unittest

from csvprofile.columns import profile_columns, read_table


def csv_file(text):
    path = os.path.join(tempfile.mkdtemp(), "table.csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path


class ReadTable(unittest.TestCase):
    def test_header_and_rows_in_file_order(self):
        header, rows = read_table(csv_file("id,name\n1,Ann\n2,Bo\n"))
        self.assertEqual(header, ["id", "name"])
        self.assertEqual(rows, [["1", "Ann"], ["2", "Bo"]])

    def test_fields_are_trimmed_and_quoted_fields_read(self):
        header, rows = read_table(csv_file(' id , name \n 1 ,"Lee, Ann"\n'))
        self.assertEqual((header, rows), (["id", "name"], [["1", "Lee, Ann"]]))

    def test_blank_lines_are_skipped(self):
        header, rows = read_table(csv_file("\nid,name\n\n1,Ann\n\n\n2,Bo\n\n"))
        self.assertEqual(rows, [["1", "Ann"], ["2", "Bo"]])

    def test_header_only(self):
        self.assertEqual(read_table(csv_file("id,name\n")), (["id", "name"], []))

    def test_no_header_raises(self):
        for text in ("", "\n\n"):
            with self.assertRaises(ValueError, msg=repr(text)):
                read_table(csv_file(text))

    def test_wrong_field_count_raises(self):
        for text in ("id,name\n1\n", "id,name\n1,Ann,extra\n"):
            with self.assertRaises(ValueError, msg=repr(text)):
                read_table(csv_file(text))

    def test_data_files(self):
        header, rows = read_table(os.path.join("data", "orders.csv"))
        self.assertEqual(header, ["order_id", "customer_id", "amount_eur", "ordered_on"])
        self.assertEqual(len(rows), 80)
        header, rows = read_table(os.path.join("data", "customers.csv"))
        self.assertEqual(header, ["customer_id", "name", "email", "country"])
        self.assertEqual(len(rows), 50)
        self.assertEqual(rows[9], ["C010", "Customer 10", "", "FR"])


class ProfileColumns(unittest.TestCase):
    def test_types(self):
        header = ["i", "f", "d", "t", "m", "neg"]
        rows = [["1", "1.5", "2024-02-29", "a", "", "-3"],
                ["-2", "2", "2023-12-01", "1x", "", "-0.5"],
                ["30", "-0.25", "1999-01-31", "2024-01-01", "", "7"]]
        self.assertEqual([c["type"] for c in profile_columns(header, rows)], ["int", "float", "date", "text", "text", "float"])

    def test_bad_dates_are_text(self):
        for value in ("2024-02-30", "2024-2-3", "20240203", "2024-13-01"):
            self.assertEqual(profile_columns(["d"], [["2024-01-01"], [value]])[0]["type"], "text", value)

    def test_missing_values_are_left_out_of_the_type(self):
        self.assertEqual(profile_columns(["i"], [["1"], [""], ["2"]])[0]["type"], "int")

    def test_nulls_pct_and_distinct(self):
        profile = profile_columns(["id", "email"], [["1", "a"], ["2", ""], ["2", "a"], ["3", "b"], ["4", ""]])
        self.assertEqual(profile, [{"name": "id", "type": "int", "nulls": 0, "null_pct": 0.0, "distinct": 4},
                                   {"name": "email", "type": "text", "nulls": 2, "null_pct": 40.0, "distinct": 2}])
        self.assertIsInstance(profile[1]["null_pct"], float)

    def test_pct_is_rounded_to_one_place(self):
        self.assertEqual(profile_columns(["x"], [[""], ["a"], ["b"]])[0]["null_pct"], 33.3)

    def test_no_rows(self):
        self.assertEqual(profile_columns(["a", "b"], []),
                         [{"name": "a", "type": "text", "nulls": 0, "null_pct": 0.0, "distinct": 0},
                          {"name": "b", "type": "text", "nulls": 0, "null_pct": 0.0, "distinct": 0}])

    def test_data_files(self):
        profile = profile_columns(*read_table(os.path.join("data", "orders.csv")))
        self.assertEqual([(c["name"], c["type"], c["nulls"], c["distinct"]) for c in profile],
                         [("order_id", "int", 0, 78), ("customer_id", "text", 0, 50), ("amount_eur", "float", 0, 80),
                          ("ordered_on", "date", 0, 28)])
        profile = profile_columns(*read_table(os.path.join("data", "customers.csv")))
        self.assertEqual([(c["name"], c["nulls"], c["null_pct"], c["distinct"]) for c in profile],
                         [("customer_id", 0, 0.0, 50), ("name", 0, 0.0, 50), ("email", 5, 10.0, 45), ("country", 0, 0.0, 3)])


if __name__ == "__main__":
    unittest.main()
