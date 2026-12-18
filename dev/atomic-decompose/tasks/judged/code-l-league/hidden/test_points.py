import unittest

from league.points import match_points, points_table, wins_draws_losses


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


FIXTURES = [fx(1, "a", "b", 2, 0, "played"), fx(1, "c", "d", 1, 1, "played"), fx(2, "a", "c", 0, 3, "forfeit", "a"),
            fx(2, "d", "b", 1, 2, "played"), fx(3, "b", "c"), fx(3, "d", "a", status="postponed")]


class PointsTests(unittest.TestCase):
    def test_match_points(self):
        self.assertEqual(match_points(FIXTURES[0]), (3, 0))
        self.assertEqual(match_points(FIXTURES[1]), (1, 1))
        self.assertEqual(match_points(FIXTURES[2]), (0, 3))

    def test_match_points_custom(self):
        self.assertEqual(match_points(FIXTURES[0], win=2, draw=1), (2, 0))
        self.assertEqual(match_points(FIXTURES[1], win=2, draw=0), (0, 0))

    def test_match_points_refuses_no_result(self):
        for f in FIXTURES[4:]:
            with self.assertRaises(ValueError):
                match_points(f)

    def test_points_table(self):
        self.assertEqual(points_table(FIXTURES), {"a": 3, "b": 3, "c": 4, "d": 1})
        self.assertEqual(list(points_table(FIXTURES)), ["a", "b", "c", "d"])

    def test_points_table_custom_and_unplayed(self):
        self.assertEqual(points_table(FIXTURES, win=2, draw=1), {"a": 2, "b": 2, "c": 3, "d": 1})
        self.assertEqual(points_table([fx(1, "x", "y")]), {"x": 0, "y": 0})
        self.assertEqual(points_table([]), {})

    def test_wins_draws_losses(self):
        self.assertEqual(wins_draws_losses(FIXTURES), {"a": (1, 0, 1), "b": (1, 0, 1), "c": (1, 1, 0), "d": (0, 1, 1)})


if __name__ == "__main__":
    unittest.main()
