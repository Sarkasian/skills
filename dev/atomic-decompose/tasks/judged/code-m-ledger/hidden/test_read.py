"""Part `read`: `read_ledger` on files whose rows are good, plus one file with rows that have the wrong number of
fields, the plainest rejection, to see the line numbers. `read_ledger` calls `row_problem`, so `validation.py` has
to be there and tell four fields from five."""
import os
import tempfile
import unittest
from decimal import Decimal

from ledger.reading import read_ledger

HEADER = "date,description,category,amount\n"


def csv_file(text):
    path = os.path.join(tempfile.mkdtemp(), "ledger.csv")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path


class Read(unittest.TestCase):
    def test_entries_in_file_order(self):
        entries, rejected = read_ledger(csv_file(HEADER + "2024-01-05,Groceries,food,82.40\n2024-01-09,Rent,rent,950\n"))
        self.assertEqual(rejected, [])
        self.assertEqual(entries, [{"date": "2024-01-05", "description": "Groceries", "category": "food", "amount": Decimal("82.40")},
                                   {"date": "2024-01-09", "description": "Rent", "category": "rent", "amount": Decimal("950")}])

    def test_amounts_are_decimals(self):
        entries, _ = read_ledger(csv_file(HEADER + "2024-01-05,A,x,0.10\n2024-01-05,B,x,0.20\n2024-01-05,C,x,-3.5\n"))
        for entry in entries:
            self.assertIsInstance(entry["amount"], Decimal)
        self.assertEqual(sum(e["amount"] for e in entries), Decimal("-3.20"))

    def test_fields_are_trimmed_and_quoted_fields_read(self):
        entries, _ = read_ledger(csv_file(HEADER + ' 2024-01-05 ,"Coffee, beans", food , 7.5 \n'))
        self.assertEqual(entries, [{"date": "2024-01-05", "description": "Coffee, beans", "category": "food", "amount": Decimal("7.5")}])

    def test_blank_lines_are_skipped(self):
        entries, rejected = read_ledger(csv_file(HEADER + "\n2024-01-05,A,x,1\n\n\n2024-01-06,B,y,2\n\n"))
        self.assertEqual([e["description"] for e in entries], ["A", "B"])
        self.assertEqual(rejected, [])

    def test_rejected_rows_carry_their_line_number(self):
        text = HEADER + "2024-01-05,A,x,1\n2024-01-05,B,x,1,extra\n\n2024-01-05,C,x,1\nonly one field\n"
        entries, rejected = read_ledger(csv_file(text))
        self.assertEqual([e["description"] for e in entries], ["A", "C"])
        self.assertEqual([tuple(r) for r in rejected], [(3, "wrong number of fields"), (6, "wrong number of fields")])

    def test_header_only(self):
        self.assertEqual(read_ledger(csv_file(HEADER)), ([], []))

    def test_wrong_header(self):
        for text in ("date,description,amount\n2024-01-05,A,1\n", "Date,Description,Category,Amount\n", "2024-01-05,A,x,1\n"):
            with self.assertRaises(ValueError, msg=repr(text)):
                read_ledger(csv_file(text))

    def test_utf8_text(self):
        entries, _ = read_ledger(csv_file(HEADER + "2024-01-05,Caf\u00e9 cr\u00e8me,caf\u00e9,3.20\n"))
        self.assertEqual((entries[0]["description"], entries[0]["category"]), ("Caf\u00e9 cr\u00e8me", "caf\u00e9"))


if __name__ == "__main__":
    unittest.main()
