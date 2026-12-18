"""Part `books`: new_state, add_book, find_book, set_copies, remove_book. States are built by hand in the stated shape."""
import unittest

from library.books import add_book, find_book, new_state, remove_book, set_copies

EMPTY = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def book(book_id, copies=1, title="T", author="A", year=2000):
    return {"id": book_id, "title": title, "author": author, "year": year, "copies": copies}


class Books(unittest.TestCase):
    def test_new_state_is_empty(self):
        s = new_state()
        self.assertEqual(s, EMPTY)
        self.assertIsNot(new_state()["books"], s["books"])

    def test_add_book_stores_and_returns_the_dict(self):
        s = state()
        got = add_book(s, "b1", " Dune ", " Frank Herbert ", 1965, 3)
        self.assertEqual(got, {"id": "b1", "title": "Dune", "author": "Frank Herbert", "year": 1965, "copies": 3})
        self.assertIs(s["books"]["b1"], got)
        self.assertEqual(add_book(s, "b2", "Emma", "Jane Austen", 1815)["copies"], 1)
        self.assertEqual(sorted(s["books"]), ["b1", "b2"])

    def test_add_book_refusals(self):
        s = state(books={"b1": book("b1")})
        bad = [("", "T", "A", 2000, 1), ("b 2", "T", "A", 2000, 1), (7, "T", "A", 2000, 1), ("b1", "T", "A", 2000, 1),
               ("b2", "  ", "A", 2000, 1), ("b2", "T", "", 2000, 1), ("b2", "T", "A", 0, 1), ("b2", "T", "A", 10000, 1),
               ("b2", "T", "A", "2000", 1), ("b2", "T", "A", True, 1), ("b2", "T", "A", 2000, 0), ("b2", "T", "A", 2000, 1.0)]
        for args in bad:
            with self.assertRaises(ValueError, msg=repr(args)):
                add_book(s, *args)
        self.assertEqual(list(s["books"]), ["b1"])

    def test_find_book(self):
        s = state(books={"b1": book("b1")})
        self.assertIs(find_book(s, "b1"), s["books"]["b1"])
        with self.assertRaises(KeyError):
            find_book(s, "b2")

    def test_set_copies(self):
        loans = [{"book": "b1", "member": "m1", "out": "2024-01-01", "due": "2024-01-15", "returned": None},
                 {"book": "b1", "member": "m2", "out": "2024-01-01", "due": "2024-01-15", "returned": None},
                 {"book": "b1", "member": "m3", "out": "2024-01-01", "due": "2024-01-15", "returned": "2024-01-10"}]
        s = state(books={"b1": book("b1", copies=5)}, loans=loans)
        self.assertEqual(set_copies(s, "b1", 2)["copies"], 2)
        self.assertEqual(s["books"]["b1"]["copies"], 2)
        for copies in (1, 0, -1, "3", 2.5, True):
            with self.assertRaises(ValueError, msg=repr(copies)):
                set_copies(s, "b1", copies)
        self.assertEqual(s["books"]["b1"]["copies"], 2)
        with self.assertRaises(KeyError):
            set_copies(s, "b9", 3)

    def test_remove_book_drops_its_reservations(self):
        reservations = [{"book": "b1", "member": "m1", "placed": "2024-01-01"}, {"book": "b2", "member": "m1", "placed": "2024-01-02"},
                        {"book": "b1", "member": "m2", "placed": "2024-01-03"}]
        loans = [{"book": "b1", "member": "m3", "out": "2024-01-01", "due": "2024-01-15", "returned": "2024-01-10"}]
        s = state(books={"b1": book("b1"), "b2": book("b2")}, reservations=reservations, loans=loans)
        remove_book(s, "b1")
        self.assertEqual(list(s["books"]), ["b2"])
        self.assertEqual(s["reservations"], [{"book": "b2", "member": "m1", "placed": "2024-01-02"}])
        self.assertEqual(len(s["loans"]), 1)

    def test_remove_book_refusals(self):
        loans = [{"book": "b1", "member": "m1", "out": "2024-01-01", "due": "2024-01-15", "returned": None}]
        s = state(books={"b1": book("b1", copies=2)}, loans=loans)
        with self.assertRaises(ValueError):
            remove_book(s, "b1")
        with self.assertRaises(KeyError):
            remove_book(s, "b2")
        self.assertEqual(list(s["books"]), ["b1"])


if __name__ == "__main__":
    unittest.main()
