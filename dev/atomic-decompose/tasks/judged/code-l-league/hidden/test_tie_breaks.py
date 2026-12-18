import unittest

from league.tiebreaks import DEFAULT, positions, sort_rows, ties


def row(team, points, diff, for_):
    return {"team": team, "name": team.upper(), "played": 3, "won": 0, "drawn": 0, "lost": 0, "for": for_,
            "against": for_ - diff, "diff": diff, "points": points}


ROWS = [row("d", 4, 0, 3), row("a", 7, 2, 5), row("c", 4, 0, 3), row("b", 7, 2, 5), row("e", 1, -4, 1)]


class TieBreakTests(unittest.TestCase):
    def test_default(self):
        self.assertEqual(DEFAULT, ("points", "diff", "for"))

    def test_sort_rows_default(self):
        self.assertEqual([r["team"] for r in sort_rows(ROWS)], ["a", "b", "c", "d", "e"])
        self.assertEqual([r["team"] for r in ROWS], ["d", "a", "c", "b", "e"])

    def test_sort_rows_criteria(self):
        rows = [row("a", 6, 1, 9), row("b", 6, 2, 2), row("c", 6, 1, 4)]
        self.assertEqual([r["team"] for r in sort_rows(rows, ("points", "for"))], ["a", "c", "b"])
        self.assertEqual([r["team"] for r in sort_rows(rows, ("diff",))], ["b", "a", "c"])

    def test_ties(self):
        self.assertEqual(ties(ROWS), [["a", "b"], ["c", "d"]])
        self.assertEqual(ties(ROWS, ("points",)), [["a", "b"], ["c", "d"]])
        self.assertEqual(ties([row("a", 3, 1, 1), row("b", 3, 1, 2)]), [])

    def test_ties_group_of_three(self):
        rows = [row("c", 3, 0, 0), row("a", 3, 0, 0), row("b", 3, 0, 0), row("d", 0, 0, 0)]
        self.assertEqual(ties(rows), [["a", "b", "c"]])

    def test_positions(self):
        self.assertEqual(positions(ROWS), {"a": 1, "b": 1, "c": 3, "d": 3, "e": 5})
        self.assertEqual(positions([row("x", 1, 0, 0)]), {"x": 1})


if __name__ == "__main__":
    unittest.main()
