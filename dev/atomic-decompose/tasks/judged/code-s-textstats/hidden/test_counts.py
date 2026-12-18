"""Part `counts`: count_text alone."""
import unittest

from textstats.counts import count_text


class Counts(unittest.TestCase):
    def test_keys_and_types(self):
        got = count_text("one two\nthree")
        self.assertEqual(set(got), {"lines", "words", "characters"})
        self.assertTrue(all(isinstance(v, int) for v in got.values()))

    def test_empty_text(self):
        self.assertEqual(count_text(""), {"lines": 0, "words": 0, "characters": 0})

    def test_lines_follow_the_newline_rule(self):
        for text, lines in (("a", 1), ("a\n", 1), ("a\nb", 2), ("a\n\n", 2), ("\n", 1), ("a\nb\nc\n", 3)):
            self.assertEqual(count_text(text)["lines"], lines, repr(text))

    def test_words_are_split_runs(self):
        self.assertEqual(count_text("The end.  Really,\tyes\n")["words"], 4)
        self.assertEqual(count_text("   \n\t ")["words"], 0)

    def test_characters_is_the_length(self):
        self.assertEqual(count_text("ab\ncd\n")["characters"], 6)
        self.assertEqual(count_text("héllo wörld")["characters"], 11)


if __name__ == "__main__":
    unittest.main()
