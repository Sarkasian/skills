"""Part `parsing`: parse on token lists built by hand (never by tokenize)."""
import unittest

from sheet.parser import parse


def num(text):
    return ("number", text)


def name(text):
    return ("name", text)


def op(text):
    return ("op", text)


LP, RP, COMMA, COLON = ("lparen", "("), ("rparen", ")"), ("comma", ","), ("colon", ":")
ONE, TWO, THREE = ("num", 1.0), ("num", 2.0), ("num", 3.0)


class Parsing(unittest.TestCase):
    def test_primaries(self):
        self.assertEqual(parse([num("2.5")]), ("num", 2.5))
        self.assertEqual(parse([num("12")]), ("num", 12.0))
        self.assertIsInstance(parse([num("12")])[1], float)
        self.assertEqual(parse([("string", "hi")]), ("str", "hi"))
        self.assertEqual(parse([name("A1")]), ("cell", "A1"))
        self.assertEqual(parse([name("ZZ99")]), ("cell", "ZZ99"))
        self.assertEqual(parse([name("A1"), COLON, name("B3")]), ("range", "A1", "B3"))
        self.assertEqual(parse([LP, num("1"), RP]), ONE)

    def test_calls(self):
        self.assertEqual(parse([name("SUM"), LP, name("A1"), COLON, name("A3"), RP]), ("call", "SUM", [("range", "A1", "A3")]))
        self.assertEqual(parse([name("IF"), LP, name("A1"), COMMA, num("1"), COMMA, num("2"), RP]),
                         ("call", "IF", [("cell", "A1"), ONE, TWO]))
        self.assertEqual(parse([name("CONCAT"), LP, RP]), ("call", "CONCAT", []))
        self.assertEqual(parse([name("A1"), LP, num("1"), RP]), ("call", "A1", [ONE]))  # a call whatever the name
        self.assertEqual(parse([name("MAX"), LP, num("1"), COMMA, name("MIN"), LP, num("2"), COMMA, num("3"), RP, RP]),
                         ("call", "MAX", [ONE, ("call", "MIN", [TWO, THREE])]))

    def test_precedence(self):
        self.assertEqual(parse([num("1"), op("+"), num("2"), op("*"), num("3")]), ("bin", "+", ONE, ("bin", "*", TWO, THREE)))
        self.assertEqual(parse([num("1"), op("*"), num("2"), op("^"), num("3")]), ("bin", "*", ONE, ("bin", "^", TWO, THREE)))
        self.assertEqual(parse([num("1"), op("&"), num("2"), op("+"), num("3")]), ("bin", "&", ONE, ("bin", "+", TWO, THREE)))
        self.assertEqual(parse([num("1"), op("<"), num("2"), op("&"), num("3")]), ("bin", "<", ONE, ("bin", "&", TWO, THREE)))
        self.assertEqual(parse([LP, num("1"), op("+"), num("2"), RP, op("*"), num("3")]), ("bin", "*", ("bin", "+", ONE, TWO), THREE))

    def test_associativity(self):
        self.assertEqual(parse([num("1"), op("-"), num("2"), op("-"), num("3")]), ("bin", "-", ("bin", "-", ONE, TWO), THREE))
        self.assertEqual(parse([num("1"), op("/"), num("2"), op("*"), num("3")]), ("bin", "*", ("bin", "/", ONE, TWO), THREE))
        self.assertEqual(parse([num("2"), op("^"), num("3"), op("^"), num("2")]), ("bin", "^", TWO, ("bin", "^", THREE, TWO)))
        self.assertEqual(parse([num("1"), op("<"), num("2"), op("="), num("1")]), ("bin", "=", ("bin", "<", ONE, TWO), ONE))
        self.assertEqual(parse([num("1"), op("&"), num("2"), op("&"), num("3")]), ("bin", "&", ("bin", "&", ONE, TWO), THREE))

    def test_unary_minus(self):
        self.assertEqual(parse([op("-"), num("2")]), ("neg", TWO))
        self.assertEqual(parse([op("-"), num("2"), op("^"), num("2")]), ("bin", "^", ("neg", TWO), TWO))
        self.assertEqual(parse([op("-"), op("-"), num("3")]), ("neg", ("neg", THREE)))
        self.assertEqual(parse([num("1"), op("-"), op("-"), num("2")]), ("bin", "-", ONE, ("neg", TWO)))
        self.assertEqual(parse([num("1"), op("*"), op("-"), name("A1")]), ("bin", "*", ONE, ("neg", ("cell", "A1"))))

    def test_every_operator(self):
        for text in ("+", "-", "*", "/", "^", "&", "=", "<>", "<", "<=", ">", ">="):
            self.assertEqual(parse([name("A1"), op(text), num("1")]), ("bin", text, ("cell", "A1"), ONE), text)

    def test_refusals(self):
        bad = [[], [num("1"), op("+")], [op("+"), num("1")], [LP, num("1")], [num("1"), RP], [num("1"), num("2")],
               [name("SUM")], [name("SUM"), LP, num("1"), COMMA, RP], [name("A1"), COLON], [name("A1"), COLON, num("1")],
               [name("A1"), COLON, name("SUM")], [name("A1"), COLON, name("B2"), COLON, name("C3")],
               [name("TOTAL")], [name("A0")], [name("AAAA1")], [name("A01")], [num("1"), op("*"), op("*"), num("2")], [COMMA],
               [name("IF"), LP, num("1"), num("2"), RP], [LP, RP], [("op", "!"), num("1")], [num("1"), op("^"), op("^"), num("2")]]
        for tokens in bad:
            with self.assertRaises(ValueError, msg=repr(tokens)):
                parse(tokens)

    def test_whole_formula(self):
        tokens = [name("IF"), LP, name("A1"), op(">"), num("0"), COMMA, name("SUM"), LP, name("B1"), COLON, name("B3"), RP, op("/"),
                  name("A1"), COMMA, ("string", "none"), RP, op("&"), ("string", "!")]
        self.assertEqual(parse(tokens),
                         ("bin", "&", ("call", "IF", [("bin", ">", ("cell", "A1"), ("num", 0.0)),
                                                      ("bin", "/", ("call", "SUM", [("range", "B1", "B3")]), ("cell", "A1")),
                                                      ("str", "none")]), ("str", "!")))


if __name__ == "__main__":
    unittest.main()
