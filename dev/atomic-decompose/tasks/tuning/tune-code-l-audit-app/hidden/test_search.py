"""Part `search`: `search`. The defect: words are compared with regard to case."""
import unittest

from shop.search import search

ITEMS = ["Red Apple", "green pear", "Apple pie", "Pear tart", "apple-green tea"]


class Search(unittest.TestCase):
    def test_every_word_must_match_in_original_order(self):
        self.assertEqual(search(ITEMS, "pear"), ["green pear", "Pear tart"])
        self.assertEqual(search(ITEMS, "green apple"), ["apple-green tea"])
        self.assertEqual(search(ITEMS, "tea pie"), [])

    def test_without_regard_to_case(self):
        self.assertEqual(search(ITEMS, "apple"), ["Red Apple", "Apple pie", "apple-green tea"])
        self.assertEqual(search(ITEMS, "APPLE PIE"), ["Apple pie"])
        self.assertEqual(search(ITEMS, "Green"), ["green pear", "apple-green tea"])

    def test_no_words_gives_every_item(self):
        self.assertEqual(search(ITEMS, ""), ITEMS)
        self.assertEqual(search(ITEMS, "   "), ITEMS)
        self.assertEqual(search([], "apple"), [])


if __name__ == "__main__":
    unittest.main()
