"""Part `top-words`: top_words alone."""
import unittest

from textstats.words import top_words


def pairs(result):
    return [(w, c) for w, c in result]


class TopWords(unittest.TestCase):
    def test_most_frequent_first(self):
        self.assertEqual(pairs(top_words("b a b c b a", 10)), [("b", 3), ("a", 2), ("c", 1)])

    def test_lowercased_and_stripped(self):
        self.assertEqual(pairs(top_words("Hello, hello! Bye.", 10)), [("hello", 2), ("bye", 1)])
        self.assertEqual(pairs(top_words('"Quoted" (quoted) -- quoted;', 10)), [("quoted", 3)])

    def test_inner_characters_stay(self):
        self.assertEqual(pairs(top_words("don't don't e-mail", 10)), [("don't", 2), ("e-mail", 1)])

    def test_words_that_become_empty_are_dropped(self):
        self.assertEqual(pairs(top_words("-- ... a !!!", 10)), [("a", 1)])
        self.assertEqual(pairs(top_words("", 10)), [])

    def test_ties_are_alphabetical(self):
        self.assertEqual(pairs(top_words("pear apple fig apple pear fig", 10)), [("apple", 2), ("fig", 2), ("pear", 2)])
        self.assertEqual(pairs(top_words("b B a A c", 10)), [("a", 2), ("b", 2), ("c", 1)])

    def test_n_limits_the_list(self):
        self.assertEqual(pairs(top_words("c c c b b a", 2)), [("c", 3), ("b", 2)])
        self.assertEqual(pairs(top_words("c c c b b a", 0)), [])
        self.assertEqual(len(top_words("x y", 10)), 2)

    def test_default_n_is_ten(self):
        text = " ".join(f"w{i}" for i in range(15))
        self.assertEqual(len(top_words(text)), 10)


if __name__ == "__main__":
    unittest.main()
