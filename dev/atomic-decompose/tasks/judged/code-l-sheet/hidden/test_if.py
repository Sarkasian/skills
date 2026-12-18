"""Part `if`: truth, logic and COUNTS; values built here, error values plain one-tuples."""
import unittest

from sheet.logic import COUNTS, logic, truth

DIV = ("#DIV/0!",)
VAL = ("#VALUE!",)
NAME = ("#NAME?",)


class If(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(COUNTS, {"IF": (2, 3), "AND": (1, None), "OR": (1, None), "NOT": (1, 1),
                                  "ISERROR": (1, 1), "ISBLANK": (1, 1), "ISNUMBER": (1, 1), "ISTEXT": (1, 1)})
        self.assertEqual(logic("XOR", [1.0]), NAME)
        self.assertEqual(logic("if", [1.0, 2.0]), NAME)

    def test_truth(self):
        self.assertIs(truth(1.0), True)
        self.assertIs(truth(-0.5), True)
        self.assertIs(truth(0.0), False)
        self.assertIs(truth(None), False)
        self.assertIs(truth("TRUE"), True)
        self.assertIs(truth("true"), True)
        self.assertIs(truth("False"), False)
        self.assertEqual(truth("yes"), VAL)
        self.assertEqual(truth(""), VAL)
        self.assertEqual(truth("1"), VAL)
        self.assertEqual(truth(DIV), DIV)

    def test_if(self):
        self.assertEqual(logic("IF", [1.0, "yes", "no"]), "yes")
        self.assertEqual(logic("IF", [0.0, "yes", "no"]), "no")
        self.assertEqual(logic("IF", [None, "yes", "no"]), "no")
        self.assertEqual(logic("IF", ["TRUE", 2.0, 3.0]), 2.0)
        self.assertEqual(logic("IF", [0.0, "yes"]), 0.0)
        self.assertEqual(logic("IF", [1.0, "yes"]), "yes")
        self.assertIsNone(logic("IF", [1.0, None, 2.0]))
        self.assertEqual(logic("IF", [1.0, DIV, 2.0]), DIV)  # the chosen branch is returned as it is
        self.assertEqual(logic("IF", [0.0, DIV, 2.0]), 2.0)  # the branch not chosen is discarded, error or not
        self.assertEqual(logic("IF", [1.0, 2.0, DIV]), 2.0)
        self.assertEqual(logic("IF", [DIV, 1.0, 2.0]), DIV)
        self.assertEqual(logic("IF", ["maybe", 1.0, 2.0]), VAL)

    def test_wrong_number_of_arguments(self):
        self.assertEqual(logic("IF", [1.0]), VAL)
        self.assertEqual(logic("IF", [1.0, 2.0, 3.0, 4.0]), VAL)
        self.assertEqual(logic("AND", []), VAL)
        self.assertEqual(logic("NOT", [1.0, 0.0]), VAL)
        self.assertEqual(logic("ISERROR", []), VAL)
        self.assertEqual(logic("ISBLANK", [None, None]), VAL)

    def test_and_or_not(self):
        self.assertEqual(logic("AND", [1.0, "TRUE", 2.0]), 1.0)
        self.assertEqual(logic("AND", [1.0, 0.0]), 0.0)
        self.assertEqual(logic("AND", [None]), 0.0)
        self.assertEqual(logic("OR", [0.0, None, "false"]), 0.0)
        self.assertEqual(logic("OR", [0.0, 3.0]), 1.0)
        self.assertEqual(logic("NOT", [0.0]), 1.0)
        self.assertEqual(logic("NOT", ["TRUE"]), 0.0)
        self.assertEqual(logic("NOT", [None]), 1.0)
        for name in ("AND", "OR", "NOT"):
            self.assertIsInstance(logic(name, [1.0]), float, name)

    def test_and_or_not_errors(self):
        self.assertEqual(logic("AND", [1.0, DIV, VAL]), DIV)
        self.assertEqual(logic("OR", [1.0, DIV]), DIV)  # no short-circuit: the error comes first
        self.assertEqual(logic("AND", [0.0, NAME]), NAME)
        self.assertEqual(logic("AND", [1.0, "maybe"]), VAL)
        self.assertEqual(logic("OR", ["maybe", DIV]), VAL)
        self.assertEqual(logic("NOT", [DIV]), DIV)

    def test_is_functions(self):
        self.assertEqual(logic("ISERROR", [DIV]), 1.0)
        self.assertEqual(logic("ISERROR", [1.0]), 0.0)
        self.assertEqual(logic("ISERROR", [None]), 0.0)
        self.assertEqual(logic("ISBLANK", [None]), 1.0)
        self.assertEqual(logic("ISBLANK", [""]), 0.0)
        self.assertEqual(logic("ISBLANK", [0.0]), 0.0)
        self.assertEqual(logic("ISNUMBER", [0.0]), 1.0)
        self.assertEqual(logic("ISNUMBER", ["1"]), 0.0)
        self.assertEqual(logic("ISNUMBER", [DIV]), 0.0)
        self.assertEqual(logic("ISTEXT", [""]), 1.0)
        self.assertEqual(logic("ISTEXT", [1.0]), 0.0)
        self.assertEqual(logic("ISTEXT", [VAL]), 0.0)
        self.assertIsInstance(logic("ISTEXT", [VAL]), float)


if __name__ == "__main__":
    unittest.main()
