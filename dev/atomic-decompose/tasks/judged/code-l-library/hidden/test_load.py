"""Part `load`: load, load_or_new, import_books_csv. Files are written by hand in the stated format (never by `save`)."""
import json
import os
import tempfile
import unittest

from library.load import import_books_csv, load, load_or_new

EMPTY = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


class Load(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "library.json")

    def write(self, text):
        with open(self.path, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def write_json(self, data):
        self.write(json.dumps(data))

    def test_load_returns_the_state(self):
        full = state(books={"b1": {"id": "b1", "title": "Dune", "author": "Frank Herbert", "year": 1965, "copies": 2}},
                     members={"m1": {"id": "m1", "name": "Ann", "joined": "2024-01-01"}},
                     loans=[{"book": "b1", "member": "m1", "out": "2024-03-01", "due": "2024-03-15", "returned": None}],
                     reservations=[{"book": "b1", "member": "m1", "placed": "2024-03-02"}], fines={"m1": 125},
                     history=[{"when": "2024-03-01", "kind": "lend", "book": "b1", "member": "m1"}])
        self.write_json(full)
        got = load(self.path)
        self.assertEqual(got, full)
        self.assertIsInstance(got["fines"]["m1"], int)
        self.write_json(EMPTY)
        self.assertEqual(load(self.path), EMPTY)

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            load(os.path.join(self.tmp, "missing.json"))

    def test_not_json(self):
        for text in ("", "{", "not json", "[1, 2]\n{"):
            self.write(text)
            with self.assertRaises(ValueError, msg=repr(text)):
                load(self.path)

    def test_wrong_shape(self):
        bad = [[], "x", 3, {}, {k: v for k, v in EMPTY.items() if k != "history"}, dict(EMPTY, extra=1),
               dict(EMPTY, books=[]), dict(EMPTY, members=[]), dict(EMPTY, loans={}), dict(EMPTY, reservations={}),
               dict(EMPTY, fines=[]), dict(EMPTY, history={}), dict(EMPTY, fines={"m1": "25"}), dict(EMPTY, fines={"m1": 2.5}),
               dict(EMPTY, fines={"m1": True}), dict(EMPTY, fines={"m1": None})]
        for data in bad:
            self.write_json(data)
            with self.assertRaises(ValueError, msg=repr(data)):
                load(self.path)

    def test_load_or_new(self):
        self.assertEqual(load_or_new(os.path.join(self.tmp, "missing.json")), EMPTY)
        self.write_json(state(fines={"m1": 5}))
        self.assertEqual(load_or_new(self.path), state(fines={"m1": 5}))
        self.write("{")
        with self.assertRaises(ValueError):
            load_or_new(self.path)

    def test_import_books_csv(self):
        path = os.path.join(self.tmp, "books.csv")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write('id,title,author,year,copies\nb1, Dune ,Frank Herbert,1965,2\n\n"b2","Emma, a novel","Jane Austen",1815,1\n'
                    "b1,Other,Other,2000,9\n\n")
        s = state(books={"b0": {"id": "b0", "title": "T", "author": "A", "year": 2000, "copies": 1}})
        self.assertEqual(import_books_csv(s, path), 2)
        self.assertEqual(s["books"]["b1"], {"id": "b1", "title": "Dune", "author": "Frank Herbert", "year": 1965, "copies": 2})
        self.assertEqual(s["books"]["b2"], {"id": "b2", "title": "Emma, a novel", "author": "Jane Austen", "year": 1815, "copies": 1})
        self.assertEqual(sorted(s["books"]), ["b0", "b1", "b2"])
        self.assertEqual(import_books_csv(s, path), 0)

    def test_import_books_csv_refusals(self):
        path = os.path.join(self.tmp, "books.csv")
        bad = ["id,title,author,copies,year\nb1,T,A,1,2000\n", "ID,Title,Author,Year,Copies\n", "",
               "id,title,author,year,copies\nb1,T,A,2000\n", "id,title,author,year,copies\nb1,T,A,2000,1,extra\n",
               "id,title,author,year,copies\nb1,T,A,MCMLXV,1\n", "id,title,author,year,copies\nb1,T,A,2000,one\n",
               "id,title,author,year,copies\nb1,T,A,2000,-1\n", "id,title,author,year,copies\nb1,T,A,2000.0,1\n"]
        for text in bad:
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            with self.assertRaises(ValueError, msg=repr(text)):
                import_books_csv(state(), path)


if __name__ == "__main__":
    unittest.main()
