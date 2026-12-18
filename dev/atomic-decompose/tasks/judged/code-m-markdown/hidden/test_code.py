"""Part `code`: `code_block(lines, i)` and `code_spans(text, outside)` alone. The content here has no character
that needs escaping, though the module is expected to call `escape` and so needs `escaping.py` to import."""
import unittest

from mdhtml.code import code_block, code_spans

F = "```"


class CodeBlocks(unittest.TestCase):
    def test_block(self):
        self.assertEqual(code_block([F, "line one", "  indented", F], 0), ("<pre><code>line one\n  indented\n</code></pre>", 4))

    def test_content_is_not_formatted(self):
        lines = [F, "*a* **b** [c](d) `e`", "# not a heading", "- not an item", F]
        self.assertEqual(code_block(lines, 0), ("<pre><code>*a* **b** [c](d) `e`\n# not a heading\n- not an item\n</code></pre>", 5))

    def test_empty_block(self):
        self.assertEqual(code_block([F, F], 0), ("<pre><code></code></pre>", 2))

    def test_unclosed_block_runs_to_the_end(self):
        self.assertEqual(code_block([F, "a", "b"], 0), ("<pre><code>a\nb\n</code></pre>", 3))

    def test_blank_lines_inside_are_kept(self):
        self.assertEqual(code_block([F, "a", "", "b", F], 0), ("<pre><code>a\n\nb\n</code></pre>", 5))

    def test_starts_in_the_middle_and_stops_at_the_first_closing_fence(self):
        lines = ["x", F, "a", F, F, "b", F]
        self.assertEqual(code_block(lines, 1), ("<pre><code>a\n</code></pre>", 4))
        self.assertEqual(code_block(lines, 4), ("<pre><code>b\n</code></pre>", 7))

    def test_not_a_block(self):
        for text in ("plain", "", "``", "````", F + " ", " " + F, "`a`"):
            self.assertIsNone(code_block([text, F], 0), repr(text))


class CodeSpans(unittest.TestCase):
    def test_span(self):
        self.assertEqual(code_spans("use `x = 1` here", str), "use <code>x = 1</code> here")

    def test_outside_is_applied_to_the_text_around_spans(self):
        self.assertEqual(code_spans("a `b` c", str.upper), "A <code>b</code> C")
        self.assertEqual(code_spans("`b` c", str.upper), "<code>b</code> C")
        self.assertEqual(code_spans("a `b`", str.upper), "A <code>b</code>")
        self.assertEqual(code_spans("no span", str.upper), "NO SPAN")

    def test_span_content_is_kept_as_written(self):
        self.assertEqual(code_spans("`*a*`", str.upper), "<code>*a*</code>")
        self.assertEqual(code_spans("`[a](u)`", str.upper), "<code>[a](u)</code>")
        self.assertEqual(code_spans("`**a**`", str.upper), "<code>**a**</code>")

    def test_two_spans(self):
        self.assertEqual(code_spans("`a` and `b`", str), "<code>a</code> and <code>b</code>")
        self.assertEqual(code_spans("`a``b`", str), "<code>a</code><code>b</code>")

    def test_unclosed_backtick_is_plain(self):
        self.assertEqual(code_spans("a ` b", str), "a ` b")
        self.assertEqual(code_spans("a ` b", str.upper), "A ` B")


if __name__ == "__main__":
    unittest.main()
