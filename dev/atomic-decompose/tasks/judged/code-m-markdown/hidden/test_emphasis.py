"""Part `emphasis`: `emphasis(text)` alone, on text with nothing to escape and no code span."""
import unittest

from mdhtml.emphasis import emphasis


class Emphasis(unittest.TestCase):
    def test_em(self):
        self.assertEqual(emphasis("*a*"), "<em>a</em>")
        self.assertEqual(emphasis("say *hello there* now"), "say <em>hello there</em> now")

    def test_strong(self):
        self.assertEqual(emphasis("**a**"), "<strong>a</strong>")
        self.assertEqual(emphasis("say **hello there** now"), "say <strong>hello there</strong> now")

    def test_both_on_one_line(self):
        self.assertEqual(emphasis("*a* and **b**"), "<em>a</em> and <strong>b</strong>")
        self.assertEqual(emphasis("**b** and *a*"), "<strong>b</strong> and <em>a</em>")

    def test_several_of_a_kind(self):
        self.assertEqual(emphasis("*a* *b* *c*"), "<em>a</em> <em>b</em> <em>c</em>")
        self.assertEqual(emphasis("**a** **b**"), "<strong>a</strong> <strong>b</strong>")

    def test_unclosed_marks_are_plain(self):
        self.assertEqual(emphasis("a * b"), "a * b")
        self.assertEqual(emphasis("*open"), "*open")
        self.assertEqual(emphasis("**open"), "**open")
        self.assertEqual(emphasis("2 * 3 * 4"), "2 <em> 3 </em> 4")
        self.assertEqual(emphasis("a ** b"), "a ** b")

    def test_inside_other_markup_is_left_alone(self):
        self.assertEqual(emphasis('<a href="u">*a*</a>'), '<a href="u"><em>a</em></a>')
        self.assertEqual(emphasis("x &amp; *y*"), "x &amp; <em>y</em>")

    def test_plain_text_is_unchanged(self):
        self.assertEqual(emphasis("nothing to see"), "nothing to see")
        self.assertEqual(emphasis(""), "")


if __name__ == "__main__":
    unittest.main()
