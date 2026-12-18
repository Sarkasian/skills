import unittest

from league.h2h import break_tie, head_to_head, record_between


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


FIXTURES = [fx(1, "a", "b", 2, 0, "played"), fx(1, "c", "d", 1, 1, "played"), fx(2, "b", "a", 1, 1, "played"),
            fx(2, "a", "c", 0, 3, "forfeit", "a"), fx(3, "b", "a", 3, 0, "played"), fx(3, "a", "b"),
            fx(4, "d", "a", 5, 0, "played")]


class HeadToHeadTests(unittest.TestCase):
    def test_record_between(self):
        self.assertEqual(record_between(FIXTURES, "a", "b"), (1, 1, 1))
        self.assertEqual(record_between(FIXTURES, "b", "a"), (1, 1, 1))
        self.assertEqual(record_between(FIXTURES, "a", "c"), (0, 0, 1))
        self.assertEqual(record_between(FIXTURES, "b", "d"), (0, 0, 0))

    def test_head_to_head_rows(self):
        rows = head_to_head(FIXTURES, ["b", "a"])
        self.assertEqual([r["team"] for r in rows], ["a", "b"])
        self.assertEqual(rows[0], {"team": "a", "name": "a", "played": 3, "won": 1, "drawn": 1, "lost": 1, "for": 3,
                                   "against": 4, "diff": -1, "points": 4})
        self.assertEqual(rows[1]["points"], 4)
        self.assertEqual(rows[1]["for"], 4)

    def test_head_to_head_ignores_outsiders(self):
        rows = head_to_head(FIXTURES, ["a", "d"])
        self.assertEqual([(r["team"], r["played"], r["points"]) for r in rows], [("a", 1, 0), ("d", 1, 3)])

    def test_head_to_head_no_meetings(self):
        rows = head_to_head(FIXTURES, ["b", "d"])
        self.assertEqual([(r["team"], r["played"], r["points"], r["diff"]) for r in rows], [("b", 0, 0, 0), ("d", 0, 0, 0)])

    def test_break_tie(self):
        self.assertEqual(break_tie(FIXTURES, ["a", "b"]), ["b", "a"])
        self.assertEqual(break_tie(FIXTURES, ["a", "c", "d"]), ["d", "c", "a"])

    def test_break_tie_criteria_and_fallback_to_id(self):
        self.assertEqual(break_tie(FIXTURES, ["a", "b"], ("points",)), ["a", "b"])
        self.assertEqual(break_tie(FIXTURES, ["b", "d"]), ["b", "d"])


if __name__ == "__main__":
    unittest.main()
