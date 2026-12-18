import unittest

from league.form import form, letters, longest_run, streak, team_results


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


FIXTURES = [fx(3, "a", "b", 1, 1, "played"), fx(1, "a", "c", 2, 0, "played"), fx(2, "c", "a", 0, 3, "forfeit", "c"),
            fx(4, "b", "a", 2, 1, "played"), fx(5, "a", "c"), fx(6, "a", "b", 1, 0, "played"), fx(7, "c", "a", 0, 2, "played"),
            fx(8, "b", "c", 0, 0, "played")]


class FormTests(unittest.TestCase):
    def test_team_results_ordered_by_round(self):
        self.assertEqual([f["round"] for f in team_results(FIXTURES, "a")], [1, 2, 3, 4, 6, 7])
        self.assertEqual(team_results(FIXTURES, "zzz"), [])

    def test_letters(self):
        self.assertEqual(letters(FIXTURES, "a"), "WWDLWW")
        self.assertEqual(letters(FIXTURES, "c"), "LLLD")
        self.assertEqual(letters(FIXTURES, "zzz"), "")

    def test_form(self):
        self.assertEqual(form(FIXTURES, "a"), "WDLWW")
        self.assertEqual(form(FIXTURES, "a", 2), "WW")
        self.assertEqual(form(FIXTURES, "c", 10), "LLLD")
        with self.assertRaises(ValueError):
            form(FIXTURES, "a", 0)

    def test_streak(self):
        self.assertEqual(streak(FIXTURES, "a"), ("W", 2))
        self.assertEqual(streak(FIXTURES, "c"), ("D", 1))
        self.assertEqual(letters(FIXTURES, "b"), "DWLD")
        self.assertEqual(streak(FIXTURES, "b"), ("D", 1))
        self.assertEqual(streak(FIXTURES, "zzz"), ("", 0))

    def test_longest_run(self):
        self.assertEqual(longest_run(FIXTURES, "a", "W"), 2)
        self.assertEqual(longest_run(FIXTURES, "a", "WD"), 3)
        self.assertEqual(longest_run(FIXTURES, "c", "L"), 3)
        self.assertEqual(longest_run(FIXTURES, "a", "X"), 0)


if __name__ == "__main__":
    unittest.main()
