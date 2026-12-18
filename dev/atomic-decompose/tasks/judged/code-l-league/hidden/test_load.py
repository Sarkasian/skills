import json
import os
import tempfile
import unittest

from league.load import import_results_csv, load, load_or_new


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


def season():
    return {"teams": {"a": {"id": "a", "name": "Ay"}, "b": {"id": "b", "name": "Bee"}, "c": {"id": "c", "name": "Cee"}},
            "fixtures": [fx(1, "a", "b", 2, 0, "played"), fx(2, "b", "c"), fx(3, "a", "c", 0, 3, "forfeit", "a"),
                         fx(4, "c", "b", status="postponed")]}


class LoadTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "season.json")

    def tearDown(self):
        self.dir.cleanup()

    def write(self, data, text=None):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text if text is not None else json.dumps(data))

    def test_load(self):
        self.write(season())
        self.assertEqual(load(self.path), season())

    def test_load_missing_and_bad_json(self):
        with self.assertRaises(FileNotFoundError):
            load(self.path)
        self.write(None, "{not json")
        with self.assertRaises(ValueError):
            load(self.path)

    def test_load_shape_refusals(self):
        for bad in ([], {"teams": {}}, {"teams": {}, "fixtures": [], "x": 1}, {"teams": [], "fixtures": []},
                    {"teams": {}, "fixtures": {}}, {"teams": {"a": {"id": "b", "name": "A"}}, "fixtures": []},
                    {"teams": {"a": {"id": "a"}}, "fixtures": []}, {"teams": {"a": "A"}, "fixtures": []}):
            self.write(bad)
            with self.assertRaises(ValueError):
                load(self.path)

    def test_load_fixture_refusals(self):
        teams = season()["teams"]
        good = fx(1, "a", "b", 1, 0, "played")
        bad_fixtures = [dict(good, extra=1), {k: v for k, v in good.items() if k != "status"}, dict(good, round=0),
                        dict(good, round="1"), dict(good, home="z"), dict(good, away="a"), dict(good, status="done"),
                        dict(good, home_goals=-1), dict(good, away_goals=1.5), dict(good, home_goals=True),
                        dict(good, forfeit_by="c")]
        for bad in bad_fixtures:
            self.write({"teams": teams, "fixtures": [bad]})
            with self.assertRaises(ValueError):
                load(self.path)
        self.write({"teams": teams, "fixtures": [good]})
        self.assertEqual(load(self.path)["fixtures"], [good])

    def test_load_or_new(self):
        self.assertEqual(load_or_new(self.path), {"teams": {}, "fixtures": []})
        self.write(season())
        self.assertEqual(load_or_new(self.path), season())

    def test_import_results_csv(self):
        s = season()
        path = os.path.join(self.dir.name, "r.csv")
        with open(path, "w", encoding="utf-8") as f:
            f.write("round,home,away,home_goals,away_goals\n2, b ,c,1,1\n\n4,c,b,0,2\n")
        self.assertEqual(import_results_csv(s, path), 2)
        self.assertEqual((s["fixtures"][1]["home_goals"], s["fixtures"][1]["away_goals"], s["fixtures"][1]["status"]),
                         (1, 1, "played"))
        self.assertEqual((s["fixtures"][3]["away_goals"], s["fixtures"][3]["status"]), (2, "played"))

    def test_import_results_csv_refusals(self):
        path = os.path.join(self.dir.name, "r.csv")
        cases = [("round,home,away,goals\n", ValueError), ("round,home,away,home_goals,away_goals\n2,b,c,1\n", ValueError),
                 ("round,home,away,home_goals,away_goals\n2,b,c,x,1\n", ValueError),
                 ("round,home,away,home_goals,away_goals\n2,c,b,1,1\n", KeyError),
                 ("round,home,away,home_goals,away_goals\n3,a,c,1,1\n", ValueError)]
        for text, error in cases:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            with self.assertRaises(error):
                import_results_csv(season(), path)


if __name__ == "__main__":
    unittest.main()
