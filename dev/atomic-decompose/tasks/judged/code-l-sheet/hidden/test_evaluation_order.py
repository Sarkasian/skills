"""Part `evaluation-order`: topological_order on dependency dicts built by hand, which needs nothing else; references,
which expands ranges and so needs `names.py` and `ranges.py`; and evaluate, the whole pipeline, which cannot run
without every other module (tokens, parser, arith, aggregate, logic, text, cycles, errors) and is given here only the
plainest sheets."""
import unittest

from sheet.evaluate import evaluate, references, topological_order

DIV = ("#DIV/0!",)


class TopologicalOrder(unittest.TestCase):
    def test_reads_come_first(self):
        self.assertEqual(topological_order({"C1": {"B1"}, "B1": {"A1"}}), ["A1", "B1", "C1"])
        self.assertEqual(topological_order({"A1": {"B1"}, "B1": {"C1"}}), ["C1", "B1", "A1"])

    def test_ties_in_plain_string_order(self):
        self.assertEqual(topological_order({"B1": set(), "A10": set(), "A2": set(), "C1": {"A2", "B1"}}), ["A10", "A2", "B1", "C1"])
        self.assertEqual(topological_order({"A1": {"Z1", "B1"}}), ["B1", "Z1", "A1"])
        self.assertEqual(topological_order({"Z1": {"A1"}, "B1": set()}), ["A1", "B1", "Z1"])

    def test_cells_only_read_are_included_once(self):
        order = topological_order({"A1": {"B1", "C1"}, "D1": {"B1"}})
        self.assertEqual(sorted(order), ["A1", "B1", "C1", "D1"])
        self.assertEqual(order, ["B1", "C1", "A1", "D1"])

    def test_empty_and_singletons(self):
        self.assertEqual(topological_order({}), [])
        self.assertEqual(topological_order({"A1": set()}), ["A1"])
        self.assertEqual(topological_order({"A1": set(), "A2": set()}), ["A1", "A2"])

    def test_cycle_is_refused(self):
        for deps in ({"A1": {"A1"}}, {"A1": {"B1"}, "B1": {"A1"}}, {"A1": {"B1"}, "B1": {"C1"}, "C1": {"A1"}, "D1": set()}):
            with self.assertRaises(ValueError, msg=repr(deps)):
                topological_order(deps)


class References(unittest.TestCase):
    def test_cells_through_every_node(self):
        self.assertEqual(references(("num", 1.0)), set())
        self.assertEqual(references(("str", "A1")), set())
        self.assertEqual(references(("cell", "A1")), {"A1"})
        self.assertEqual(references(("neg", ("cell", "B2"))), {"B2"})
        self.assertEqual(references(("bin", "+", ("cell", "A1"), ("bin", "*", ("num", 2.0), ("cell", "C3")))), {"A1", "C3"})
        self.assertEqual(references(("call", "IF", [("cell", "A1"), ("cell", "A1"), ("str", "x")])), {"A1"})
        self.assertEqual(references(("call", "CONCAT", [])), set())

    def test_ranges_are_expanded(self):
        self.assertEqual(references(("range", "A1", "B2")), {"A1", "B1", "A2", "B2"})
        self.assertEqual(references(("range", "B2", "A1")), {"A1", "B1", "A2", "B2"})
        self.assertEqual(references(("call", "SUM", [("range", "A1", "A3"), ("cell", "Z9")])), {"A1", "A2", "A3", "Z9"})
        self.assertEqual(references(("range", "Z1", "AB1")), {"Z1", "AA1", "AB1"})


class Evaluate(unittest.TestCase):
    def test_literals_and_arithmetic(self):
        got = evaluate({"A1": "2", "A2": "3.5", "A3": "=A1+A2*2", "A4": "hello", "A5": "=A4", "A6": "=B9", "A7": "= 1 / 0"})
        self.assertEqual(got, {"A1": 2.0, "A2": 3.5, "A3": 9.0, "A4": "hello", "A5": "hello", "A6": None, "A7": DIV})
        self.assertEqual(evaluate({}), {})

    def test_order_cycles_and_parse_errors(self):
        got = evaluate({"A1": "=A2+1", "A2": "=A3+1", "A3": "1", "B1": "=B2", "B2": "=B1", "B3": "=B1+1", "C1": "=1+", "C2": "=C1"})
        self.assertEqual(got, {"A1": 3.0, "A2": 2.0, "A3": 1.0, "B1": ("#CYCLE!",), "B2": ("#CYCLE!",), "B3": ("#CYCLE!",),
                               "C1": ("#PARSE!",), "C2": ("#PARSE!",)})


if __name__ == "__main__":
    unittest.main()
