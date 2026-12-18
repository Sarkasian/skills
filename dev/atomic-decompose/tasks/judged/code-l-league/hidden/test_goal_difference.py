import unittest

from league.goals import biggest_win, clean_sheets, goal_difference, goals_for_against


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


FIXTURES = [fx(1, "a", "b", 2, 0, "played"), fx(1, "c", "d", 1, 1, "played"), fx(2, "a", "c", 0, 3, "forfeit", "a"),
            fx(2, "d", "b", 1, 4, "played"), fx(3, "b", "c"), fx(3, "d", "a", status="postponed")]


class GoalsTests(unittest.TestCase):
    def test_goals_for_against(self):
        self.assertEqual(goals_for_against(FIXTURES), {"a": (2, 3), "b": (4, 3), "c": (4, 1), "d": (2, 5)})

    def test_goals_for_against_without_results(self):
        self.assertEqual(goals_for_against(FIXTURES[4:]), {"a": (0, 0), "b": (0, 0), "c": (0, 0), "d": (0, 0)})

    def test_goal_difference(self):
        self.assertEqual(goal_difference(FIXTURES), {"a": -1, "b": 1, "c": 3, "d": -3})

    def test_biggest_win_first_of_largest_margin(self):
        self.assertIs(biggest_win(FIXTURES), FIXTURES[2])
        self.assertIs(biggest_win(FIXTURES[:2]), FIXTURES[0])

    def test_biggest_win_none(self):
        self.assertIsNone(biggest_win([]))
        self.assertIsNone(biggest_win([FIXTURES[1], FIXTURES[4]]))

    def test_clean_sheets(self):
        self.assertEqual(clean_sheets(FIXTURES), {"a": 1, "b": 0, "c": 1, "d": 0})


if __name__ == "__main__":
    unittest.main()
