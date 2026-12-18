"""Part `lists`: `list_block(lines, i, inline)` alone, with `str` standing in for the inline renderer. One case
ends a list at a heading line, which only needs the list module to see that the line is not an item."""
import unittest

from mdhtml.lists import list_block


class Lists(unittest.TestCase):
    def test_unordered(self):
        self.assertEqual(list_block(["- a", "- b", "- c"], 0, str), ("<ul><li>a</li><li>b</li><li>c</li></ul>", 3))

    def test_ordered_numbers_ignored(self):
        self.assertEqual(list_block(["1. a", "2. b"], 0, str), ("<ol><li>a</li><li>b</li></ol>", 2))
        self.assertEqual(list_block(["7. a", "7. b", "12. c"], 0, str), ("<ol><li>a</li><li>b</li><li>c</li></ol>", 3))

    def test_item_text_is_trimmed(self):
        self.assertEqual(list_block(["-   a   ", "- b"], 0, str), ("<ul><li>a</li><li>b</li></ul>", 2))

    def test_inline_is_applied_to_each_item(self):
        self.assertEqual(list_block(["- a", "- b"], 0, str.upper), ("<ul><li>A</li><li>B</li></ul>", 2))

    def test_blank_line_ends_a_list(self):
        self.assertEqual(list_block(["- a", "", "- b"], 0, str), ("<ul><li>a</li></ul>", 1))
        self.assertEqual(list_block(["- a", "", "- b"], 2, str), ("<ul><li>b</li></ul>", 3))

    def test_different_kinds_are_different_lists(self):
        lines = ["- a", "1. b", "- c"]
        self.assertEqual(list_block(lines, 0, str), ("<ul><li>a</li></ul>", 1))
        self.assertEqual(list_block(lines, 1, str), ("<ol><li>b</li></ol>", 2))
        self.assertEqual(list_block(lines, 2, str), ("<ul><li>c</li></ul>", 3))

    def test_not_items(self):
        for text in ("-a", "1.a", "a - b", "1 a", "", "plain", "# h"):
            self.assertIsNone(list_block([text], 0, str), repr(text))

    def test_a_line_that_is_not_an_item_ends_the_list(self):
        self.assertEqual(list_block(["- a", "# B", "- c"], 0, str), ("<ul><li>a</li></ul>", 1))
        self.assertEqual(list_block(["- a", "text", "- c"], 0, str), ("<ul><li>a</li></ul>", 1))


if __name__ == "__main__":
    unittest.main()
