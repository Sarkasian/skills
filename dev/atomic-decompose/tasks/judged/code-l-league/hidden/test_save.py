import json
import os
import tempfile
import unittest

from league.save import export_fixtures_csv, save


def fx(round_no, home, away, hg=None, ag=None, status="scheduled", by=None):
    return {"round": round_no, "home": home, "away": away, "home_goals": hg, "away_goals": ag, "status": status,
            "forfeit_by": by}


def season():
    return {"teams": {"b": {"id": "b", "name": "Bee"}, "a": {"id": "a", "name": "Ay"}},
            "fixtures": [fx(1, "a", "b", 2, 0, "played"), fx(2, "b", "a"), fx(3, "a", "b", 0, 3, "forfeit", "a")]}


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "season.json")

    def tearDown(self):
        self.dir.cleanup()

    def test_save_round_trips(self):
        save(season(), self.path)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), season())

    def test_save_format(self):
        save(season(), self.path)
        with open(self.path, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text, json.dumps(season(), indent=2, sort_keys=True) + "\n")
        self.assertLess(text.index('"fixtures"'), text.index('"teams"'))

    def test_save_overwrites(self):
        save(season(), self.path)
        save({"teams": {}, "fixtures": []}, self.path)
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(f.read(), '{\n  "fixtures": [],\n  "teams": {}\n}\n')

    def test_export_fixtures_csv(self):
        path = os.path.join(self.dir.name, "f.csv")
        self.assertEqual(export_fixtures_csv(season(), path), 3)
        with open(path, encoding="utf-8", newline="") as f:
            self.assertEqual(f.read(), "round,home,away,home_goals,away_goals,status,forfeit_by\n"
                                       "1,a,b,2,0,played,\n2,b,a,,,scheduled,\n3,a,b,0,3,forfeit,a\n")

    def test_export_empty(self):
        path = os.path.join(self.dir.name, "f.csv")
        self.assertEqual(export_fixtures_csv({"teams": {}, "fixtures": []}, path), 0)
        with open(path, encoding="utf-8", newline="") as f:
            self.assertEqual(f.read(), "round,home,away,home_goals,away_goals,status,forfeit_by\n")


if __name__ == "__main__":
    unittest.main()
