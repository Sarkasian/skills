"""Part `tokens`: tokenize on formula bodies."""
import unittest

from sheet.tokens import tokenize


def tokens(text):
    return [tuple(t) for t in tokenize(text)]


class Tokens(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(tokens("12"), [("number", "12")])
        self.assertEqual(tokens("3.50"), [("number", "3.50")])
        self.assertEqual(tokens("0.5 7"), [("number", "0.5"), ("number", "7")])
        self.assertEqual(tokens("1+2.25"), [("number", "1"), ("op", "+"), ("number", "2.25")])

    def test_strings(self):
        self.assertEqual(tokens('"hi"'), [("string", "hi")])
        self.assertEqual(tokens('"say ""hi"""'), [("string", 'say "hi"')])
        self.assertEqual(tokens('""'), [("string", "")])
        self.assertEqual(tokens('"a, b" & "c"'), [("string", "a, b"), ("op", "&"), ("string", "c")])
        self.assertEqual(tokens('"A1 + 2"'), [("string", "A1 + 2")])
        for bad in ('"abc', '"abc""', '"'):
            with self.assertRaises(ValueError, msg=bad):
                tokenize(bad)

    def test_names_are_upper_cased(self):
        self.assertEqual(tokens("a1"), [("name", "A1")])
        self.assertEqual(tokens("sum"), [("name", "SUM")])
        self.assertEqual(tokens("Sum(A1)"), [("name", "SUM"), ("lparen", "("), ("name", "A1"), ("rparen", ")")])
        self.assertEqual(tokens("_x9 ab_c"), [("name", "_X9"), ("name", "AB_C")])
        self.assertEqual(tokens("A1:b2"), [("name", "A1"), ("colon", ":"), ("name", "B2")])

    def test_operators_longest_match(self):
        self.assertEqual([t for _, t in tokens("+ - * / ^ & = <> < <= > >=")],
                         ["+", "-", "*", "/", "^", "&", "=", "<>", "<", "<=", ">", ">="])
        self.assertTrue(all(k == "op" for k, _ in tokens("+ - * / ^ & = <> < <= > >=")))
        self.assertEqual(tokens("A1<=B2"), [("name", "A1"), ("op", "<="), ("name", "B2")])
        self.assertEqual(tokens("A1<>B2"), [("name", "A1"), ("op", "<>"), ("name", "B2")])
        self.assertEqual(tokens("A1>=B2"), [("name", "A1"), ("op", ">="), ("name", "B2")])
        self.assertEqual(tokens("1<-2"), [("number", "1"), ("op", "<"), ("op", "-"), ("number", "2")])
        self.assertEqual(tokens("1=<2"), [("number", "1"), ("op", "="), ("op", "<"), ("number", "2")])

    def test_punctuation_and_whitespace(self):
        self.assertEqual(tokens("IF( A1 , 1,2 )"),
                         [("name", "IF"), ("lparen", "("), ("name", "A1"), ("comma", ","), ("number", "1"), ("comma", ","),
                          ("number", "2"), ("rparen", ")")])
        self.assertEqual(tokens("\t ( ) \t"), [("lparen", "("), ("rparen", ")")])
        self.assertEqual(tokens(""), [])
        self.assertEqual(tokens("   "), [])

    def test_whole_formula(self):
        self.assertEqual(tokens('SUM(A1:A3)*2 & " kg"'),
                         [("name", "SUM"), ("lparen", "("), ("name", "A1"), ("colon", ":"), ("name", "A3"), ("rparen", ")"),
                          ("op", "*"), ("number", "2"), ("op", "&"), ("string", " kg")])

    def test_bad_characters(self):
        for bad in ("1 $ 2", "A1 ; B2", "x!", "[1]", "1 ? 2", "é", "5.", ".5", "1..2"):
            with self.assertRaises(ValueError, msg=bad):
                tokenize(bad)


if __name__ == "__main__":
    unittest.main()
