"""Part `search`: search_books, books_by_author, books_in_years, search_members. States are built by hand."""
import unittest

from library.search import books_by_author, books_in_years, search_books, search_members


def state(**parts):
    s = {"books": {}, "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []}
    s.update(parts)
    return s


def book(book_id, title, author, year):
    return {"id": book_id, "title": title, "author": author, "year": year, "copies": 1}


BOOKS = {"b1": book("b1", "Dune", "Frank Herbert", 1965), "b2": book("b2", "Dune Messiah", "Frank Herbert", 1969),
         "b3": book("b3", "Emma", "Jane Austen", 1815), "b4": book("b4", "Persuasion", "Jane Austen", 1817),
         "b5": book("b5", "The Hobbit", "J. R. R. Tolkien", 1937), "b6": book("b6", "Dune", "Anne Other", 2001)}


def ids(books):
    return [b["id"] for b in books]


class Search(unittest.TestCase):
    def setUp(self):
        self.s = state(books=dict(BOOKS))

    def test_search_books_every_word_in_title_or_author(self):
        self.assertEqual(ids(search_books(self.s, "dune")), ["b6", "b1", "b2"])
        self.assertEqual(ids(search_books(self.s, "DUNE herbert")), ["b1", "b2"])
        self.assertEqual(ids(search_books(self.s, "austen")), ["b3", "b4"])
        self.assertEqual(ids(search_books(self.s, "  the   hobbit ")), ["b5"])
        self.assertEqual(ids(search_books(self.s, "dune austen")), [])
        self.assertEqual(ids(search_books(self.s, "her")), ["b6", "b1", "b2"])  # Anne Other, Frank Herbert

    def test_search_books_with_no_words_gives_every_book(self):
        self.assertEqual(ids(search_books(self.s, "")), ["b6", "b1", "b2", "b3", "b4", "b5"])
        self.assertEqual(ids(search_books(self.s, "   ")), ["b6", "b1", "b2", "b3", "b4", "b5"])
        self.assertEqual(search_books(state(), ""), [])

    def test_search_books_order_is_title_then_author_then_id(self):
        s = state(books={"b2": book("b2", "A", "Y", 2000), "b1": book("b1", "A", "Y", 2000), "b3": book("b3", "A", "X", 2000),
                         "b4": book("b4", "a", "A", 2000)})
        self.assertEqual(ids(search_books(s, "a")), ["b3", "b1", "b2", "b4"])

    def test_books_by_author(self):
        self.assertEqual(ids(books_by_author(self.s, "jane austen")), ["b3", "b4"])
        self.assertEqual(ids(books_by_author(self.s, "  Frank Herbert ")), ["b1", "b2"])
        self.assertEqual(ids(books_by_author(self.s, "Herbert")), [])
        self.assertEqual(ids(books_by_author(self.s, "")), [])

    def test_books_in_years(self):
        self.assertEqual(ids(books_in_years(self.s, 1815, 1817)), ["b3", "b4"])
        self.assertEqual(ids(books_in_years(self.s, 1965, 1965)), ["b1"])
        self.assertEqual(ids(books_in_years(self.s, 1900, 2100)), ["b5", "b1", "b2", "b6"])
        self.assertEqual(ids(books_in_years(self.s, 1970, 2000)), [])
        s = state(books={"x": book("x", "B", "A", 1950), "y": book("y", "A", "A", 1950), "z": book("z", "A", "A", 1940)})
        self.assertEqual(ids(books_in_years(s, 1900, 1999)), ["z", "y", "x"])

    def test_search_members(self):
        members = {"m1": {"id": "m1", "name": "Ann Lee", "joined": "2024-01-01"}, "m2": {"id": "m2", "name": "Bo Ann", "joined": "2024-01-01"},
                   "m3": {"id": "m3", "name": "Cy", "joined": "2024-01-01"}, "m0": {"id": "m0", "name": "Ann Lee", "joined": "2024-01-01"}}
        s = state(members=members)
        self.assertEqual([m["id"] for m in search_members(s, "ann")], ["m0", "m1", "m2"])
        self.assertEqual([m["id"] for m in search_members(s, "ann lee")], ["m0", "m1"])
        self.assertEqual([m["id"] for m in search_members(s, "")], ["m0", "m1", "m2", "m3"])
        self.assertEqual(search_members(s, "zed"), [])


if __name__ == "__main__":
    unittest.main()
