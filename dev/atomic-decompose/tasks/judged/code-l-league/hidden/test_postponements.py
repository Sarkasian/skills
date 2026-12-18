import unittest

from league.postpone import next_free_round, postpone, postponed, reschedule, rounds_complete


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


def season():
    return {"teams": {t: {"id": t, "name": t} for t in "abcd"},
            "fixtures": [fx(1, "a", "b", 1, 0, "played"), fx(1, "c", "d", 0, 3, "forfeit", "c"), fx(2, "a", "c"),
                         fx(2, "d", "b", 2, 2, "played"), fx(3, "a", "d", status="postponed"), fx(3, "b", "c")]}


class PostponeTests(unittest.TestCase):
    def test_postpone(self):
        s = season()
        f = postpone(s, 2, "a", "c")
        self.assertIs(f, s["fixtures"][2])
        self.assertEqual(f["status"], "postponed")
        self.assertIsNone(f["home_goals"])

    def test_postpone_refusals(self):
        s = season()
        for args in ((1, "a", "b"), (1, "c", "d"), (3, "a", "d")):
            with self.assertRaises(ValueError):
                postpone(s, *args)
        with self.assertRaises(KeyError):
            postpone(s, 2, "c", "a")

    def test_reschedule(self):
        s = season()
        f = reschedule(s, 3, "a", "d", 5)
        self.assertEqual((f["round"], f["status"]), (5, "scheduled"))
        self.assertIs(f, s["fixtures"][4])

    def test_reschedule_refusals(self):
        s = season()
        for bad in (0, -1, 2.0, True, "4"):
            with self.assertRaises(ValueError):
                reschedule(s, 3, "a", "d", bad)
        with self.assertRaises(ValueError):
            reschedule(s, 2, "a", "c", 4)
        with self.assertRaises(KeyError):
            reschedule(s, 9, "a", "d", 4)
        self.assertEqual(s["fixtures"][4]["round"], 3)

    def test_postponed_and_next_free_round(self):
        s = season()
        self.assertEqual([f["round"] for f in postponed(s)], [3])
        self.assertEqual(next_free_round(s), 4)
        self.assertEqual(next_free_round({"teams": {}, "fixtures": []}), 1)

    def test_rounds_complete(self):
        s = season()
        self.assertEqual(rounds_complete(s), [1])
        s["fixtures"][2]["status"], s["fixtures"][2]["home_goals"], s["fixtures"][2]["away_goals"] = "played", 1, 1
        self.assertEqual(rounds_complete(s), [1, 2])
        self.assertEqual(rounds_complete({"teams": {}, "fixtures": []}), [])


if __name__ == "__main__":
    unittest.main()
