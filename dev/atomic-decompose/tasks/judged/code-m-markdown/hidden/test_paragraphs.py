"""Part `paragraphs`: `paragraph(lines, i, inline)` with `str` standing in for the inline renderer, plus `render`
for blank lines and the shape of a document's output. Plain text only. Where a paragraph ends at another block,
the other block's module has to recognise its line."""
import unittest

from mdhtml.paragraphs import paragraph


class Paragraph(unittest.TestCase):
    def test_one_line(self):
        self.assertEqual(paragraph(["Hello."], 0, str), ("<p>Hello.</p>", 1))

    def test_lines_are_joined_by_single_spaces(self):
        self.assertEqual(paragraph(["one", "two", "three"], 0, str), ("<p>one two three</p>", 3))
        self.assertEqual(paragraph(["  one  ", "\ttwo\t"], 0, str), ("<p>one two</p>", 2))

    def test_ends_at_a_blank_line(self):
        self.assertEqual(paragraph(["one", "two", "", "three"], 0, str), ("<p>one two</p>", 2))
        self.assertEqual(paragraph(["one", "   ", "three"], 0, str), ("<p>one</p>", 1))

    def test_starts_in_the_middle(self):
        self.assertEqual(paragraph(["x", "", "one", "two"], 2, str), ("<p>one two</p>", 4))

    def test_inline_is_applied_to_the_joined_text(self):
        self.assertEqual(paragraph(["a", "b"], 0, str.upper), ("<p>A B</p>", 2))

    def test_ends_where_another_block_starts(self):
        self.assertEqual(paragraph(["one", "# h"], 0, str), ("<p>one</p>", 1))
        self.assertEqual(paragraph(["one", "- item"], 0, str), ("<p>one</p>", 1))
        self.assertEqual(paragraph(["one", "1. item"], 0, str), ("<p>one</p>", 1))
        self.assertEqual(paragraph(["one", "```"], 0, str), ("<p>one</p>", 1))

    def test_plain_marks_stay(self):
        self.assertEqual(paragraph(["3 - 2 = 1. Yes (really) [sure]."], 0, str), ("<p>3 - 2 = 1. Yes (really) [sure].</p>", 1))


class Document(unittest.TestCase):
    def test_paragraphs(self):
        from mdhtml import render
        self.assertEqual(render("Hello."), "<p>Hello.</p>\n")
        self.assertEqual(render("Hello.\n"), "<p>Hello.</p>\n")
        self.assertEqual(render("one\n\ntwo"), "<p>one</p>\n<p>two</p>\n")
        self.assertEqual(render("one\n   \n\n\ntwo\n\n"), "<p>one</p>\n<p>two</p>\n")

    def test_blocks_in_order_each_on_its_own_line(self):
        from mdhtml import render
        self.assertEqual(render("# T\n\ntext\n- a\n- b\n\n1. c\n```\nx\n```\nend"),
                         "<h1>T</h1>\n<p>text</p>\n<ul><li>a</li><li>b</li></ul>\n<ol><li>c</li></ol>\n<pre><code>x\n</code></pre>\n<p>end</p>\n")

    def test_empty_document(self):
        from mdhtml import render
        self.assertEqual(render(""), "")
        self.assertEqual(render("\n\n  \n"), "")

    def test_line_endings(self):
        from mdhtml import render
        self.assertEqual(render("one\r\ntwo\r\n\r\nthree\r"), "<p>one two</p>\n<p>three</p>\n")


if __name__ == "__main__":
    unittest.main()
