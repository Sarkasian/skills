"""Part `escaping`: `escape(text)` alone, then escaping where it reaches the output through the inline modules
(a code block, a code span, and `render_inline` with a link, emphasis and a span), which need those to work."""
import unittest

from mdhtml.escaping import escape

F = "```"


class Escape(unittest.TestCase):
    def test_the_four_characters(self):
        self.assertEqual(escape("&"), "&amp;")
        self.assertEqual(escape("<"), "&lt;")
        self.assertEqual(escape(">"), "&gt;")
        self.assertEqual(escape('"'), "&quot;")

    def test_in_text(self):
        self.assertEqual(escape('if a < b && c > d: print("ok")'), "if a &lt; b &amp;&amp; c &gt; d: print(&quot;ok&quot;)")

    def test_nothing_else_is_changed(self):
        self.assertEqual(escape("it's 'fine' / \\ % é ü *a* `b` [c](d) # -"), "it's 'fine' / \\ % é ü *a* `b` [c](d) # -")
        self.assertEqual(escape(""), "")

    def test_already_escaped_text_is_escaped_again(self):
        self.assertEqual(escape("&amp; &lt;"), "&amp;amp; &amp;lt;")


class EscapingReachesTheOutput(unittest.TestCase):
    def test_in_a_code_block(self):
        from mdhtml.code import code_block
        html, _ = code_block([F, "if a < b:", '    print("<b>")', F], 0)
        self.assertEqual(html, '<pre><code>if a &lt; b:\n    print(&quot;&lt;b&gt;&quot;)\n</code></pre>')

    def test_in_a_code_span(self):
        from mdhtml.code import code_spans
        self.assertEqual(code_spans("`a < b`", escape), "<code>a &lt; b</code>")

    def test_through_render_inline(self):
        from mdhtml import render_inline
        self.assertEqual(render_inline("a < b"), "a &lt; b")
        self.assertEqual(render_inline("[a & b](http://x?p=1&q=2)"), '<a href="http://x?p=1&amp;q=2">a &amp; b</a>')
        self.assertEqual(render_inline("`<` *<* [<](<)"), '<code>&lt;</code> <em>&lt;</em> <a href="&lt;">&lt;</a>')


if __name__ == "__main__":
    unittest.main()
