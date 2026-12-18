import unittest

from league.stats import goals_per_round, most_goals_round, summary


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


def season():
    return {"teams": {t: {"id": t, "name": t} for t in "abcd"},
            "fixtures": [fx(1, "a", "b", 2, 0, "played"), fx(1, "c", "d", 1, 1, "played"), fx(2, "a", "c", 0, 3, "forfeit", "a"),
                         fx(2, "d", "b", 1, 2, "played"), fx(3, "b", "c"), fx(3, "d", "a", status="postponed")]}


class StatsTests(unittest.TestCase):
    def test_summary(self):
        self.assertEqual(summary(season()), {"teams": 4, "fixtures": 6, "played": 3, "forfeits": 1, "postponed": 1,
                                             "scheduled": 1, "goals": 10, "average_goals": 2.5, "home_wins": 1,
                                             "away_wins": 2, "draws": 1})

    def test_summary_key_order(self):
        self.assertEqual(list(summary(season())),
                         ["teams", "fixtures", "played", "forfeits", "postponed", "scheduled", "goals", "average_goals",
                          "home_wins", "away_wins", "draws"])

    def test_summary_empty_and_rounding(self):
        empty = summary({"teams": {}, "fixtures": []})
        self.assertEqual((empty["teams"], empty["fixtures"], empty["goals"], empty["average_goals"]), (0, 0, 0, 0.0))
        s = {"teams": {}, "fixtures": [fx(1, "a", "b", 1, 0, "played"), fx(2, "a", "b", 1, 0, "played"),
                                       fx(3, "a", "b", 0, 0, "played")]}
        self.assertEqual(summary(s)["average_goals"], 0.67)

    def test_goals_per_round(self):
        self.assertEqual(goals_per_round(season()), {1: 4, 2: 6})
        self.assertEqual(list(goals_per_round(season())), [1, 2])
        self.assertEqual(goals_per_round({"teams": {}, "fixtures": []}), {})

    def test_most_goals_round(self):
        self.assertEqual(most_goals_round(season()), (2, 6))
        self.assertIsNone(most_goals_round({"teams": {}, "fixtures": [fx(1, "a", "b")]}))

    def test_most_goals_round_tie_takes_lowest(self):
        s = {"teams": {}, "fixtures": [fx(3, "a", "b", 2, 2, "played"), fx(1, "a", "b", 4, 0, "played")]}
        self.assertEqual(most_goals_round(s), (1, 4))


if __name__ == "__main__":
    unittest.main()
