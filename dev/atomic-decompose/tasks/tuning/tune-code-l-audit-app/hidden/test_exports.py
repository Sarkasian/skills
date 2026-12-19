"""Part `exports`: `to_csv`. The defect: a missing column or a None value comes out as the text `None`."""
import unittest

from shop.exports import to_csv


class ToCsv(unittest.TestCase):
    def test_header_and_rows_in_column_order(self):
        rows = [{"id": 1, "customer": "ann", "amount_cents": 250}, {"amount_cents": 0, "customer": "bo", "id": 2}]
        self.assertEqual(to_csv(rows, ["id", "customer", "amount_cents"]), "id,customer,amount_cents\n1,ann,250\n2,bo,0\n")

    def test_quoting_is_the_csv_modules(self):
        self.assertEqual(to_csv([{"name": 'Lee, "Ann"'}], ["name"]), 'name\n"Lee, ""Ann"""\n')

    def test_no_rows_is_the_header_alone(self):
        self.assertEqual(to_csv([], ["a", "b"]), "a,b\n")

    def test_missing_and_none_are_empty_fields(self):
        rows = [{"id": 1, "note": None}, {"id": 2}, {"id": 3, "note": "x"}]
        self.assertEqual(to_csv(rows, ["id", "note"]), "id,note\n1,\n2,\n3,x\n")

    def test_other_values_are_written_as_str(self):
        self.assertEqual(to_csv([{"a": 1.5, "b": True, "c": 0}], ["a", "b", "c"]), "a,b,c\n1.5,True,0\n")


if __name__ == "__main__":
    unittest.main()
