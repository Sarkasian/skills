"""Part `report`. `column_table` and `problems` take profiles and duplicates built here; `report` reads a file, profiles
it and finds its duplicates, so the other two parts have to work for its text to come out. The two files in `data/`
are the ones it is run on."""
import os
import unittest

from csvprofile.report import column_table, problems, report


def col(name, type_, nulls, pct, distinct):
    return {"name": name, "type": type_, "nulls": nulls, "null_pct": pct, "distinct": distinct}


ORDERS = ("# orders.csv\n"
          "\n"
          "| column | type | nulls | null % | distinct |\n"
          "| --- | --- | --- | --- | --- |\n"
          "| order_id | int | 0 | 0.0 | 78 |\n"
          "| customer_id | text | 0 | 0.0 | 50 |\n"
          "| amount_eur | float | 0 | 0.0 | 80 |\n"
          "| ordered_on | date | 0 | 0.0 | 28 |\n"
          "\n"
          "Problems:\n"
          "- duplicate order_id 1039 in rows 39, 40, 41\n")

CUSTOMERS = ("# customers.csv\n"
             "\n"
             "| column | type | nulls | null % | distinct |\n"
             "| --- | --- | --- | --- | --- |\n"
             "| customer_id | text | 0 | 0.0 | 50 |\n"
             "| name | text | 0 | 0.0 | 50 |\n"
             "| email | text | 5 | 10.0 | 45 |\n"
             "| country | text | 0 | 0.0 | 3 |\n"
             "\n"
             "Problems:\n"
             "- email is 10.0% null\n")


class ColumnTable(unittest.TestCase):
    def test_table(self):
        self.assertEqual(column_table([col("id", "int", 0, 0.0, 4), col("email", "text", 2, 40.0, 2)]),
                         "| column | type | nulls | null % | distinct |\n"
                         "| --- | --- | --- | --- | --- |\n"
                         "| id | int | 0 | 0.0 | 4 |\n"
                         "| email | text | 2 | 40.0 | 2 |\n")

    def test_empty_profile_is_the_two_header_lines(self):
        self.assertEqual(column_table([]), "| column | type | nulls | null % | distinct |\n| --- | --- | --- | --- | --- |\n")


class Problems(unittest.TestCase):
    def test_duplicates_first_then_nulls(self):
        profile = [col("id", "int", 0, 0.0, 3), col("email", "text", 1, 25.0, 3), col("city", "text", 0, 0.0, 2)]
        dupes = {"id": {"7": [2, 4]}}
        self.assertEqual(problems(profile, dupes), ["duplicate id 7 in rows 2, 4", "email is 25.0% null"])

    def test_duplicates_in_order_of_first_row_and_only_in_the_key_column(self):
        profile = [col("order_id", "int", 0, 0.0, 6), col("customer_id", "text", 0, 0.0, 5)]
        dupes = {"order_id": {"9": [5, 8], "3": [1, 6, 7]}, "customer_id": {"c": [2, 3]}}
        self.assertEqual(problems(profile, dupes), ["duplicate order_id 3 in rows 1, 6, 7", "duplicate order_id 9 in rows 5, 8"])

    def test_a_first_column_that_is_no_id_column_reports_no_duplicates(self):
        profile = [col("name", "text", 0, 0.0, 2), col("customer_id", "text", 0, 0.0, 1)]
        self.assertEqual(problems(profile, {"customer_id": {"c": [1, 2]}}), [])

    def test_threshold_is_strict(self):
        profile = [col("a", "text", 1, 1.0, 1), col("b", "text", 1, 1.1, 1), col("c", "text", 0, 0.0, 1)]
        self.assertEqual(problems(profile, {}), ["b is 1.1% null"])
        self.assertEqual(problems(profile, {}, threshold=0.5), ["a is 1.0% null", "b is 1.1% null"])
        self.assertEqual(problems(profile, {}, threshold=5), [])

    def test_nothing(self):
        self.assertEqual(problems([], {}), [])
        self.assertEqual(problems([col("id", "int", 0, 0.0, 2)], {"id": {}}), [])


class Report(unittest.TestCase):
    def test_orders(self):
        self.assertEqual(report(os.path.join("data", "orders.csv")), ORDERS)

    def test_customers(self):
        self.assertEqual(report(os.path.join("data", "customers.csv")), CUSTOMERS)

    def test_no_problems(self):
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "clean.csv")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("id,name\n1,Ann\n2,Bo\n")
        self.assertEqual(report(path), "# clean.csv\n\n| column | type | nulls | null % | distinct |\n| --- | --- | --- | --- | --- |\n"
                                       "| id | int | 0 | 0.0 | 2 |\n| name | text | 0 | 0.0 | 2 |\n\nNo problems.\n")


if __name__ == "__main__":
    unittest.main()
