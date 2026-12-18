import unittest

from league.fixtures import double_round_robin, make_fixtures, round_robin


def season(*ids):
    return {"teams": {t: {"id": t, "name": t.upper()} for t in ids}, "fixtures": []}


class RoundRobinTests(unittest.TestCase):
    def test_four_teams(self):
        self.assertEqual(round_robin(["a", "b", "c", "d"]),
                         [[("a", "d"), ("b", "c")], [("a", "c"), ("d", "b")], [("a", "b"), ("c", "d")]])

    def test_odd_count_gets_a_bye(self):
        self.assertEqual(round_robin(["a", "b", "c"]), [[("b", "c")], [("a", "c")], [("a", "b")]])

    def test_every_pair_once(self):
        ids = ["t%d" % i for i in range(6)]
        rounds = round_robin(ids)
        self.assertEqual(len(rounds), 5)
        pairs = [frozenset(p) for r in rounds for p in r]
        self.assertEqual(len(pairs), 15)
        self.assertEqual(len(set(pairs)), 15)
        for r in rounds:
            seen = [t for p in r for t in p]
            self.assertEqual(len(seen), len(set(seen)))

    def test_refusals(self):
        with self.assertRaises(ValueError):
            round_robin(["a"])
        with self.assertRaises(ValueError):
            round_robin(["a", "b", "a"])

    def test_double(self):
        rounds = double_round_robin(["a", "b", "c", "d"])
        self.assertEqual(len(rounds), 6)
        self.assertEqual(rounds[3], [("d", "a"), ("c", "b")])
        self.assertEqual(rounds[5], [("b", "a"), ("d", "c")])

    def test_make_fixtures(self):
        s = season("d", "b", "a", "c")
        self.assertEqual(make_fixtures(s), 6)
        self.assertEqual([(f["round"], f["home"], f["away"]) for f in s["fixtures"]],
                         [(1, "a", "d"), (1, "b", "c"), (2, "a", "c"), (2, "d", "b"), (3, "a", "b"), (3, "c", "d")])
        self.assertEqual(s["fixtures"][0], {"round": 1, "home": "a", "away": "d", "home_goals": None, "away_goals": None,
                                            "status": "scheduled", "forfeit_by": None})

    def test_make_fixtures_double_and_refusals(self):
        s = season("a", "b", "c")
        self.assertEqual(make_fixtures(s, double=True), 6)
        self.assertEqual(max(f["round"] for f in s["fixtures"]), 6)
        with self.assertRaises(ValueError):
            make_fixtures(s)
        with self.assertRaises(ValueError):
            make_fixtures(season("a"))


if __name__ == "__main__":
    unittest.main()
