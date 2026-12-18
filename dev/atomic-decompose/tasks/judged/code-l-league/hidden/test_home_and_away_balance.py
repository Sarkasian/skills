import unittest

from league.balance import balance, home_counts, imbalance


def fx(round_no, home, away, status="scheduled"):
    return {"round": round_no, "home": home, "away": away, "home_goals": None, "away_goals": None, "status": status,
            "forfeit_by": None}


class BalanceTests(unittest.TestCase):
    def test_home_counts(self):
        fixtures = [fx(1, "a", "b"), fx(2, "a", "c"), fx(3, "b", "c")]
        self.assertEqual(home_counts(fixtures), {"a": (2, 0), "b": (1, 1), "c": (0, 2)})
        self.assertEqual(list(home_counts([fx(1, "z", "y")])), ["y", "z"])

    def test_imbalance(self):
        self.assertEqual(imbalance([fx(1, "a", "b"), fx(2, "a", "c"), fx(3, "b", "c")]), 2)
        self.assertEqual(imbalance([fx(1, "a", "b"), fx(2, "b", "a")]), 0)
        self.assertEqual(imbalance([]), 0)

    def test_balance_swaps_when_home_leans_more(self):
        fixtures = [fx(1, "a", "b"), fx(2, "a", "c"), fx(3, "b", "c")]
        self.assertEqual(balance(fixtures), 1)
        self.assertEqual([(f["home"], f["away"]) for f in fixtures], [("a", "b"), ("c", "a"), ("b", "c")])
        self.assertEqual(imbalance(fixtures), 0)

    def test_balance_leaves_balanced_list_alone(self):
        fixtures = [fx(1, "a", "b"), fx(2, "b", "a")]
        self.assertEqual(balance(fixtures), 0)
        self.assertEqual([(f["home"], f["away"]) for f in fixtures], [("a", "b"), ("b", "a")])

    def test_balance_never_swaps_fixtures_with_other_status(self):
        fixtures = [fx(1, "a", "b"), fx(2, "a", "c", "played"), fx(3, "a", "d")]
        self.assertEqual(balance(fixtures), 1)
        self.assertEqual([(f["home"], f["away"]) for f in fixtures], [("a", "b"), ("a", "c"), ("d", "a")])

    def test_balance_equal_lean_keeps_home(self):
        fixtures = [fx(1, "a", "b"), fx(2, "c", "d"), fx(3, "a", "c")]
        self.assertEqual(balance(fixtures), 0)
        self.assertEqual(fixtures[2]["home"], "a")


if __name__ == "__main__":
    unittest.main()
