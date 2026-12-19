"""Part `profile`: `display_name`. The defect: the name is cut to 40 characters before its whitespace is tidied."""
import unittest

from shop.profile import display_name


class DisplayName(unittest.TestCase):
    def test_trim_and_collapse(self):
        self.assertEqual(display_name("  Ann   Lee "), "Ann Lee")
        self.assertEqual(display_name("Ann\t\nLee"), "Ann Lee")
        self.assertEqual(display_name("Bo"), "Bo")

    def test_cut_to_forty_after_tidying(self):
        self.assertEqual(display_name("a" * 50), "a" * 40)
        self.assertEqual(display_name("     " + "b" * 40), "b" * 40)
        self.assertEqual(display_name("   " + "ab  " * 20), "ab " * 13 + "a")

    def test_empty_is_anonymous(self):
        self.assertEqual(display_name(""), "Anonymous")
        self.assertEqual(display_name("   \t "), "Anonymous")


if __name__ == "__main__":
    unittest.main()
