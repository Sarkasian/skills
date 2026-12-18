# The command line is a composite part: it depends on teams, fixtures, balance, results,
# postpone, forfeits, table, form, stats, save and load. These checks stay minimal.
import json
import os
import subprocess
import sys
import tempfile
import unittest


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "season.json")

    def tearDown(self):
        self.dir.cleanup()

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-m", "league", "--file", self.path, *args], cwd=os.getcwd(),
                              capture_output=True, text=True)

    def test_add_team_and_draw(self):
        for team in (("ars", "Arsenal"), ("che", "Chelsea"), ("liv", "Liverpool"), ("tot", "Tottenham")):
            r = self.run_cli("add-team", *team)
            self.assertEqual((r.returncode, r.stdout), (0, f"added team {team[0]}\n"))
        r = self.run_cli("draw")
        self.assertEqual((r.returncode, r.stdout), (0, "drew 6 fixtures in 3 rounds\n"))
        with open(self.path, encoding="utf-8") as f:
            season = json.load(f)
        self.assertEqual(len(season["fixtures"]), 6)
        self.assertEqual(set(season["teams"]), {"ars", "che", "liv", "tot"})

    def test_result_table_form_summary(self):
        for team in (("a", "Ay"), ("b", "Bee")):
            self.run_cli("add-team", *team)
        self.run_cli("draw", "--double")
        r = self.run_cli("result", "1", "a", "b", "2", "1")
        self.assertEqual((r.returncode, r.stdout), (0, "recorded a 2-1 b\n"))
        r = self.run_cli("table")
        self.assertEqual(r.stdout.splitlines(), ["Pos Team          P  W  D  L  GF  GA  GD Pts",
                                                 "  1 Ay            1  1  0  0   2   1  +1   3",
                                                 "  2 Bee           1  0  0  1   1   2  -1   0"])
        self.assertEqual(self.run_cli("form", "a").stdout, "W\n")
        r = self.run_cli("summary")
        self.assertEqual(r.stdout.splitlines()[:3], ["teams: 2", "fixtures: 2", "played: 1"])
        self.assertIn("average_goals: 3.0", r.stdout.splitlines())

    def test_postpone_and_forfeit(self):
        for team in (("a", "Ay"), ("b", "Bee"), ("c", "Cee")):
            self.run_cli("add-team", *team)
        self.run_cli("draw")
        r = self.run_cli("postpone", "1", "b", "c")
        self.assertEqual((r.returncode, r.stdout), (0, "postponed b v c\n"))
        # after the draw and balance the second fixture is c at home to a
        r = self.run_cli("forfeit", "2", "c", "a", "c")
        self.assertEqual((r.returncode, r.stdout), (0, "forfeit by c\n"))
        with open(self.path, encoding="utf-8") as f:
            fixtures = json.load(f)["fixtures"]
        self.assertEqual([f["status"] for f in fixtures], ["postponed", "forfeit", "scheduled"])
        self.assertEqual(self.run_cli("form", "b").stdout, "no results\n")

    def test_errors(self):
        self.run_cli("add-team", "a", "Ay")
        r = self.run_cli("add-team", "a", "Again")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stderr.startswith("error: "))
        r = self.run_cli("form", "zzz")
        self.assertEqual((r.returncode, r.stderr), (1, "error: unknown zzz\n"))
        r = self.run_cli("result", "1", "a", "b", "1", "0")
        self.assertEqual((r.returncode, r.stderr), (1, "error: unknown (1, 'a', 'b')\n"))
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(list(json.load(f)["teams"]), ["a"])

    def test_usage(self):
        self.assertEqual(self.run_cli("no-such").returncode, 2)
        self.assertEqual(subprocess.run([sys.executable, "-m", "league", "table"], cwd=os.getcwd(),
                                        capture_output=True, text=True).returncode, 2)
        self.assertFalse(os.path.exists(self.path))


if __name__ == "__main__":
    unittest.main()
