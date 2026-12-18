"""Part `links`: `links(text)` alone, on text with nothing to escape and no code span."""
import unittest

from mdhtml.links import links


class Links(unittest.TestCase):
    def test_link(self):
        self.assertEqual(links("[docs](https://example.org/docs)"), '<a href="https://example.org/docs">docs</a>')

    def test_link_in_text(self):
        self.assertEqual(links("see [the docs](http://x/y) now"), 'see <a href="http://x/y">the docs</a> now')

    def test_two_links(self):
        self.assertEqual(links("[a](u1) and [b](u2)"), '<a href="u1">a</a> and <a href="u2">b</a>')

    def test_not_links(self):
        for text in ("[a] (u)", "[a](u v)", "[a]", "[](u)", "[a]()", "(u)[a]", "plain"):
            self.assertEqual(links(text), text, repr(text))

    def test_link_text_is_kept_as_written(self):
        self.assertEqual(links("[*a*](u)"), '<a href="u">*a*</a>')
        self.assertEqual(links("[a b. c!](u)"), '<a href="u">a b. c!</a>')

    def test_escaped_address_passes_through(self):
        self.assertEqual(links("[a](http://x?p=1&amp;q=2)"), '<a href="http://x?p=1&amp;q=2">a</a>')


if __name__ == "__main__":
    unittest.main()
