"""Part `headings`: `heading(line, inline)` alone, with `str` (identity) or `str.upper` standing in for the
inline renderer."""
import unittest

from mdhtml.headings import heading


class Headings(unittest.TestCase):
    def test_each_level(self):
        for level in range(1, 7):
            self.assertEqual(heading("#" * level + " Title", str), f"<h{level}>Title</h{level}>")

    def test_text_is_trimmed(self):
        self.assertEqual(heading("##   Spaced out   ", str), "<h2>Spaced out</h2>")

    def test_inline_is_applied_to_the_text(self):
        self.assertEqual(heading("# a *b*", str.upper), "<h1>A *B*</h1>")
        self.assertEqual(heading("### x", lambda t: "[" + t + "]"), "<h3>[x]</h3>")

    def test_not_headings(self):
        for text in ("####### seven", "#nospace", "a # in the middle", "", "  # indented", "plain"):
            self.assertIsNone(heading(text, str), repr(text))

    def test_heading_text_keeps_other_hashes(self):
        self.assertEqual(heading("# C# and F#", str), "<h1>C# and F#</h1>")
        self.assertEqual(heading("## ##", str), "<h2>##</h2>")


if __name__ == "__main__":
    unittest.main()
