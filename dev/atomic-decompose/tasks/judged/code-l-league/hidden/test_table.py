import unittest

from league.table import HEADER, render, rows


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


def season():
    return {"teams": {"ars": {"id": "ars", "name": "Arsenal"}, "che": {"id": "che", "name": "Chelsea"},
                      "liv": {"id": "liv", "name": "Liverpool"}, "tot": {"id": "tot", "name": "Tottenham Hotspur"}},
            "fixtures": [fx(1, "ars", "che", 2, 0, "played"), fx(1, "liv", "tot", 1, 1, "played"),
                         fx(2, "ars", "liv", 0, 3, "forfeit", "ars"), fx(2, "tot", "che", 1, 2, "played"),
                         fx(3, "che", "liv"), fx(3, "tot", "ars", status="postponed")]}


class TableTests(unittest.TestCase):
    def test_rows_order_and_shape(self):
        table = rows(season())
        self.assertEqual([r["team"] for r in table], ["liv", "ars", "che", "tot"])
        self.assertEqual(table[0], {"team": "liv", "name": "Liverpool", "played": 2, "won": 1, "drawn": 1, "lost": 0,
                                    "for": 4, "against": 1, "diff": 3, "points": 4})

    def test_rows_tie_breaks(self):
        table = rows(season())
        self.assertEqual([(r["team"], r["points"], r["diff"]) for r in table[1:3]], [("ars", 3, -1), ("che", 3, -1)])

    def test_rows_empty_season(self):
        s = {"teams": {"b": {"id": "b", "name": "B"}, "a": {"id": "a", "name": "A"}}, "fixtures": []}
        table = rows(s)
        self.assertEqual([r["team"] for r in table], ["a", "b"])
        self.assertEqual(table[0]["played"], 0)

    def test_header(self):
        self.assertEqual(HEADER, "Pos Team          P  W  D  L  GF  GA  GD Pts")

    def test_render(self):
        text = render(rows(season()))
        self.assertEqual(text.splitlines(), [
            "Pos Team          P  W  D  L  GF  GA  GD Pts",
            "  1 Liverpool     2  1  1  0   4   1  +3   4",
            "  2 Arsenal       2  1  0  1   2   3  -1   3",
            "  3 Chelsea       2  1  0  1   2   3  -1   3",
            "  4 Tottenham Ho  2  0  1  1   2   3  -1   1",
        ])
        self.assertTrue(text.endswith("\n"))

    def test_render_zero_difference_and_empty(self):
        row = {"team": "x", "name": "X", "played": 1, "won": 0, "drawn": 1, "lost": 0, "for": 0, "against": 0, "diff": 0,
               "points": 1}
        self.assertEqual(render([row]), HEADER + "\n  1 X             1  0  1  0   0   0   0   1\n")
        self.assertEqual(render([]), HEADER + "\n")


if __name__ == "__main__":
    unittest.main()
