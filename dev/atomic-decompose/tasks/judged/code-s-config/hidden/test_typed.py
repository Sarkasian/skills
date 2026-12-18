"""Part `typed`: get, get_int, get_float, get_bool, get_list on a dict built by hand, so no parsing is needed."""
import unittest

from simpleconf.lookup import get, get_bool, get_float, get_int, get_list

DATA = {"n": {"i": "42", "neg": "-7", "f": "2.5", "e": "1e3", "bad": "x", "frac": "3.5", "empty": ""},
        "b": {"t1": "true", "t2": "YES", "t3": "On", "t4": "1", "f1": "false", "f2": "No", "f3": "OFF", "f4": "0", "bad": "maybe"},
        "l": {"plain": "a, b,,c", "one": "solo", "empty": "", "spaces": "  x ,y  "}}


class Typed(unittest.TestCase):
    def test_get(self):
        self.assertEqual(get(DATA, "n", "i"), "42")
        self.assertEqual(get(DATA, "n", "empty"), "")
        self.assertIsNone(get(DATA, "n", "nope"))
        self.assertEqual(get(DATA, "nowhere", "i", "d"), "d")
        self.assertEqual(get(DATA, "n", "nope", 7), 7)

    def test_get_int(self):
        self.assertEqual(get_int(DATA, "n", "i"), 42)
        self.assertEqual(get_int(DATA, "n", "neg"), -7)
        for key in ("frac", "bad"):
            with self.assertRaises(ValueError):
                get_int(DATA, "n", key)

    def test_get_float(self):
        self.assertEqual(get_float(DATA, "n", "f"), 2.5)
        self.assertEqual(get_float(DATA, "n", "i"), 42.0)
        self.assertEqual(get_float(DATA, "n", "e"), 1000.0)
        with self.assertRaises(ValueError):
            get_float(DATA, "n", "bad")

    def test_get_bool(self):
        for key in ("t1", "t2", "t3", "t4"):
            self.assertIs(get_bool(DATA, "b", key), True, key)
        for key in ("f1", "f2", "f3", "f4"):
            self.assertIs(get_bool(DATA, "b", key), False, key)
        with self.assertRaises(ValueError):
            get_bool(DATA, "b", "bad")

    def test_get_list(self):
        self.assertEqual(get_list(DATA, "l", "plain"), ["a", "b", "c"])
        self.assertEqual(get_list(DATA, "l", "one"), ["solo"])
        self.assertEqual(get_list(DATA, "l", "empty"), [])
        self.assertEqual(get_list(DATA, "l", "spaces"), ["x", "y"])

    def test_defaults_when_missing(self):
        self.assertIsNone(get_int(DATA, "n", "nope"))
        self.assertEqual(get_int(DATA, "n", "nope", 5), 5)
        self.assertEqual(get_float(DATA, "nowhere", "f", 1.5), 1.5)
        self.assertIs(get_bool(DATA, "b", "nope", True), True)
        self.assertEqual(get_list(DATA, "l", "nope", ["d"]), ["d"])

    def test_bad_value_never_falls_back_to_the_default(self):
        with self.assertRaises(ValueError):
            get_int(DATA, "n", "bad", 0)
        with self.assertRaises(ValueError):
            get_bool(DATA, "b", "bad", False)


if __name__ == "__main__":
    unittest.main()
