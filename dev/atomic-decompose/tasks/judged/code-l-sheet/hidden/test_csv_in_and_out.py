"""Part `csv-in-and-out`: read_sheet and write_sheet, which name cells and so need `names.py`; and compute, the whole
pipeline on a file, which cannot run without every other module and is given only the plainest sheet. Files are
written and read back by hand."""
import os
import tempfile
import unittest

from sheet.csvio import compute, read_sheet, write_sheet


class CsvInAndOut(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "in.csv")
        self.dst = os.path.join(self.tmp, "out.csv")

    def write(self, text):
        with open(self.src, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def read(self, path):
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()

    def test_read_sheet(self):
        self.write("1,2,=A1+B1\nhello,,=A2\n")
        self.assertEqual(read_sheet(self.src), {"A1": "1", "B1": "2", "C1": "=A1+B1", "A2": "hello", "C2": "=A2"})

    def test_read_sheet_keeps_text_and_skips_empty_cells(self):
        self.write('" 12 ",,"a, b"\n\n,,,"say ""hi"""\n')
        self.assertEqual(read_sheet(self.src), {"A1": " 12 ", "C1": "a, b", "D3": 'say "hi"'})
        self.write("")
        self.assertEqual(read_sheet(self.src), {})

    def test_read_sheet_wide_rows(self):
        self.write(",".join(str(i) for i in range(1, 29)) + "\n")
        got = read_sheet(self.src)
        self.assertEqual(len(got), 28)
        self.assertEqual((got["A1"], got["Z1"], got["AA1"], got["AB1"]), ("1", "26", "27", "28"))

    def test_write_sheet(self):
        write_sheet({"A1": "1", "C1": "3", "B2": "x"}, self.dst)
        self.assertEqual(self.read(self.dst), "1,,3\n,x,\n")
        write_sheet({"B3": "only"}, self.dst)
        self.assertEqual(self.read(self.dst), ",\n,\n,only\n")
        write_sheet({"A1": "a, b", "B1": 'say "hi"'}, self.dst)
        self.assertEqual(self.read(self.dst), '"a, b","say ""hi"""\n')

    def test_write_sheet_empty_and_replacing(self):
        with open(self.dst, "w", encoding="utf-8") as f:
            f.write("old content\n" * 10)
        write_sheet({}, self.dst)
        self.assertEqual(self.read(self.dst), "")
        write_sheet({"A1": "new"}, self.dst)
        self.assertEqual(self.read(self.dst), "new\n")

    def test_compute(self):
        self.write("1,2,=A1+B1\n,,=C1*2\nhello,=A3,=1/0\n")
        values = compute(self.src, self.dst)
        self.assertEqual(values, {"A1": 1.0, "B1": 2.0, "C1": 3.0, "C2": 6.0, "A3": "hello", "B3": "hello", "C3": ("#DIV/0!",)})
        self.assertEqual(self.read(self.dst), "1,2,3\n,,6\nhello,hello,#DIV/0!\n")


if __name__ == "__main__":
    unittest.main()
