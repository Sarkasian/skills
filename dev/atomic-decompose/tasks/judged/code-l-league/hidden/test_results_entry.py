import unittest

from league.results import clear_result, find_fixture, has_result, record_result, results


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


def season():
    return {"teams": {t: {"id": t, "name": t} for t in "abc"},
            "fixtures": [fx(1, "a", "b"), fx(2, "a", "c", 1, 1, "played"), fx(3, "b", "c", 0, 3, "forfeit", "b"),
                         fx(4, "b", "a", status="postponed")]}


class ResultsTests(unittest.TestCase):
    def test_find_fixture(self):
        s = season()
        self.assertIs(find_fixture(s, 2, "a", "c"), s["fixtures"][1])
        with self.assertRaises(KeyError) as cm:
            find_fixture(s, 2, "c", "a")
        self.assertEqual(cm.exception.args[0], (2, "c", "a"))

    def test_has_result(self):
        s = season()
        self.assertEqual([has_result(f) for f in s["fixtures"]], [False, True, True, False])

    def test_results_in_order(self):
        s = season()
        self.assertEqual([f["round"] for f in results(s)], [2, 3])

    def test_record_result(self):
        s = season()
        f = record_result(s, 1, "a", "b", 2, 0)
        self.assertIs(f, s["fixtures"][0])
        self.assertEqual((f["home_goals"], f["away_goals"], f["status"]), (2, 0, "played"))

    def test_record_result_over_postponed_and_earlier_result(self):
        s = season()
        self.assertEqual(record_result(s, 4, "b", "a", 1, 2)["status"], "played")
        f = record_result(s, 2, "a", "c", 4, 4)
        self.assertEqual((f["home_goals"], f["away_goals"]), (4, 4))

    def test_record_result_refusals(self):
        s = season()
        with self.assertRaises(KeyError):
            record_result(s, 9, "a", "b", 1, 0)
        for hg, ag in ((-1, 0), (1.0, 0), (True, 0), (0, "1")):
            with self.assertRaises(ValueError):
                record_result(s, 1, "a", "b", hg, ag)
        with self.assertRaises(ValueError):
            record_result(s, 3, "b", "c", 1, 1)
        self.assertEqual(s["fixtures"][0]["status"], "scheduled")

    def test_clear_result(self):
        s = season()
        f = clear_result(s, 2, "a", "c")
        self.assertEqual((f["home_goals"], f["away_goals"], f["status"]), (None, None, "scheduled"))
        for args in ((1, "a", "b"), (3, "b", "c"), (4, "b", "a")):
            with self.assertRaises(ValueError):
                clear_result(s, *args)
        with self.assertRaises(KeyError):
            clear_result(s, 7, "a", "b")


if __name__ == "__main__":
    unittest.main()
