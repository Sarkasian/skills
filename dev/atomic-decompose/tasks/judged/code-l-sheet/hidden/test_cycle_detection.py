"""Part `cycle-detection`: dependents, reaches, on_cycle, has_cycle, tainted on dependency dicts built by hand."""
import unittest

from sheet.cycles import dependents, has_cycle, on_cycle, reaches, tainted

CHAIN = {"A1": {"B1"}, "B1": {"C1"}, "C1": set()}
LOOP = {"A1": {"B1"}, "B1": {"C1"}, "C1": {"A1"}, "D1": {"A1"}, "E1": {"D1"}, "F1": set(), "G1": {"F1"}}


class CycleDetection(unittest.TestCase):
    def test_dependents(self):
        self.assertEqual(dependents(CHAIN), {"A1": set(), "B1": {"A1"}, "C1": {"B1"}})
        self.assertEqual(dependents({"A1": {"B1", "C1"}, "D1": {"B1"}}), {"A1": set(), "B1": {"A1", "D1"}, "C1": {"A1"}, "D1": set()})
        self.assertEqual(dependents({}), {})
        self.assertEqual(dependents({"A1": {"A1"}}), {"A1": {"A1"}})

    def test_reaches(self):
        self.assertTrue(reaches(CHAIN, "A1", "C1"))
        self.assertTrue(reaches(CHAIN, "A1", "B1"))
        self.assertFalse(reaches(CHAIN, "C1", "A1"))
        self.assertFalse(reaches(CHAIN, "A1", "A1"))
        self.assertFalse(reaches(CHAIN, "Z9", "A1"))
        self.assertFalse(reaches(CHAIN, "A1", "Z9"))
        self.assertTrue(reaches(LOOP, "A1", "A1"))
        self.assertTrue(reaches(LOOP, "D1", "C1"))
        self.assertFalse(reaches(LOOP, "A1", "D1"))
        self.assertTrue(reaches({"A1": {"A1"}}, "A1", "A1"))

    def test_on_cycle(self):
        self.assertEqual(on_cycle(CHAIN), set())
        self.assertEqual(on_cycle(LOOP), {"A1", "B1", "C1"})
        self.assertEqual(on_cycle({"A1": {"A1"}, "B1": {"A1"}}), {"A1"})
        self.assertEqual(on_cycle({"A1": {"B1"}, "B1": {"A1"}, "C1": {"D1"}, "D1": {"C1"}}), {"A1", "B1", "C1", "D1"})
        self.assertEqual(on_cycle({}), set())

    def test_has_cycle(self):
        self.assertFalse(has_cycle(CHAIN))
        self.assertFalse(has_cycle({}))
        self.assertTrue(has_cycle(LOOP))
        self.assertTrue(has_cycle({"A1": {"A1"}}))
        self.assertIs(has_cycle(CHAIN), False)
        self.assertIs(has_cycle(LOOP), True)

    def test_tainted(self):
        self.assertEqual(tainted(CHAIN), set())
        self.assertEqual(tainted(LOOP), {"A1", "B1", "C1", "D1", "E1"})
        self.assertEqual(tainted({"A1": {"A1"}, "B1": {"A1"}, "C1": {"B1"}, "D1": {"C1"}, "E1": set()}), {"A1", "B1", "C1", "D1"})
        self.assertEqual(tainted({}), set())

    def test_inputs_are_not_changed(self):
        deps = {"A1": {"B1"}, "B1": {"A1"}, "C1": {"A1"}}
        copy = {k: set(v) for k, v in deps.items()}
        dependents(deps), reaches(deps, "C1", "B1"), on_cycle(deps), has_cycle(deps), tainted(deps)
        self.assertEqual(deps, copy)


if __name__ == "__main__":
    unittest.main()
