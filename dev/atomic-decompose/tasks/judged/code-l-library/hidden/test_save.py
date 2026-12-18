"""Part `save`: save, export_books_csv, export_members_csv. The files are read back with json and csv alone (never with
`load`); states are built by hand."""
import csv
import json
import os
import tempfile
import unittest

from library.save import export_books_csv, export_members_csv, save


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


FULL = state(books={"b2": {"id": "b2", "title": "Emma", "author": "Jane Austen", "year": 1815, "copies": 1},
                    "b1": {"id": "b1", "title": "Dune, part one", "author": "Frank \"F\" Herbert", "year": 1965, "copies": 2}},
             members={"m2": {"id": "m2", "name": "Bo", "joined": "2024-01-02"}, "m1": {"id": "m1", "name": "Ann Lee", "joined": "2024-01-01"}},
             loans=[{"book": "b1", "member": "m1", "out": "2024-03-01", "due": "2024-03-15", "returned": None}],
             reservations=[{"book": "b1", "member": "m2", "placed": "2024-03-02"}], fines={"m2": 125},
             history=[{"when": "2024-03-01", "kind": "lend", "book": "b1", "member": "m1"}])


class Save(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "library.json")

    def read_text(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_save_writes_the_state_as_json(self):
        save(FULL, self.path)
        self.assertEqual(json.loads(self.read_text(self.path)), FULL)

    def test_save_indent_sorted_keys_and_final_newline(self):
        save(state(fines={"m2": 1, "m1": 2}), self.path)
        text = self.read_text(self.path)
        self.assertTrue(text.endswith("}\n"), repr(text[-5:]))
        self.assertTrue(text.startswith('{\n  "books": {}'), repr(text[:30]))
        self.assertLess(text.index('"m1"'), text.index('"m2"'))
        self.assertEqual(json.loads(text), state(fines={"m2": 1, "m1": 2}))

    def test_save_replaces_the_file(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("x" * 5000)
        save(state(), self.path)
        self.assertEqual(json.loads(self.read_text(self.path)), state())

    def test_save_handles_non_ascii_and_changes_nothing(self):
        s = state(members={"m1": {"id": "m1", "name": "Caf\u00e9 \u00c5s", "joined": "2024-01-01"}})
        copy = json.loads(json.dumps(s))
        save(s, self.path)
        self.assertEqual(json.loads(self.read_text(self.path)), copy)
        self.assertEqual(s, copy)

    def test_export_books_csv(self):
        path = os.path.join(self.tmp, "books.csv")
        self.assertEqual(export_books_csv(FULL, path), 2)
        with open(path, encoding="utf-8", newline="") as f:
            rows = list(csv.reader(f))
        self.assertEqual(rows, [["id", "title", "author", "year", "copies"], ["b1", "Dune, part one", 'Frank "F" Herbert', "1965", "2"],
                                ["b2", "Emma", "Jane Austen", "1815", "1"]])
        text = self.read_text(path)
        self.assertNotIn("\r", text)
        self.assertEqual(text.splitlines()[0], "id,title,author,year,copies")

    def test_export_members_csv(self):
        path = os.path.join(self.tmp, "members.csv")
        self.assertEqual(export_members_csv(FULL, path), 2)
        self.assertEqual(self.read_text(path), "id,name,joined\nm1,Ann Lee,2024-01-01\nm2,Bo,2024-01-02\n")
        self.assertEqual(export_members_csv(state(), path), 0)
        self.assertEqual(self.read_text(path), "id,name,joined\n")


if __name__ == "__main__":
    unittest.main()
