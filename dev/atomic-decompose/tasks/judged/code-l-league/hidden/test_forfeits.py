import unittest

from league.forfeits import expelled, forfeit, forfeit_count, forfeits_by


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


def season():
    return {"teams": {t: {"id": t, "name": t} for t in "abcd"},
            "fixtures": [fx(1, "a", "b"), fx(1, "c", "d", 0, 3, "forfeit", "c"), fx(2, "a", "c", status="postponed"),
                         fx(2, "d", "b", 2, 2, "played"), fx(3, "c", "a", 0, 3, "forfeit", "c"), fx(3, "b", "d", 3, 0, "forfeit", "d")]}


class ForfeitTests(unittest.TestCase):
    def test_forfeit_by_home(self):
        s = season()
        f = forfeit(s, 1, "a", "b", "a")
        self.assertIs(f, s["fixtures"][0])
        self.assertEqual((f["status"], f["forfeit_by"], f["home_goals"], f["away_goals"]), ("forfeit", "a", 0, 3))

    def test_forfeit_by_away_from_postponed_with_goals(self):
        s = season()
        f = forfeit(s, 2, "a", "c", "c", goals=2)
        self.assertEqual((f["status"], f["forfeit_by"], f["home_goals"], f["away_goals"]), ("forfeit", "c", 2, 0))

    def test_forfeit_refusals(self):
        s = season()
        with self.assertRaises(KeyError):
            forfeit(s, 1, "b", "a", "a")
        with self.assertRaises(ValueError):
            forfeit(s, 1, "a", "b", "d")
        with self.assertRaises(ValueError):
            forfeit(s, 2, "d", "b", "d")
        with self.assertRaises(ValueError):
            forfeit(s, 1, "c", "d", "d")
        self.assertEqual(s["fixtures"][0]["status"], "scheduled")

    def test_forfeits_by(self):
        s = season()
        self.assertEqual(forfeits_by(s, "c"), 2)
        self.assertEqual(forfeits_by(s, "d"), 1)
        self.assertEqual(forfeits_by(s, "a"), 0)

    def test_forfeit_count(self):
        s = season()
        self.assertEqual(forfeit_count(s), {"c": 2, "d": 1})
        self.assertEqual(list(forfeit_count(s)), ["c", "d"])
        self.assertEqual(forfeit_count({"teams": {}, "fixtures": []}), {})

    def test_expelled(self):
        s = season()
        self.assertEqual(expelled(s), [])
        self.assertEqual(expelled(s, 2), ["c"])
        self.assertEqual(expelled(s, 1), ["c", "d"])


if __name__ == "__main__":
    unittest.main()
