import unittest

from league.teams import add_team, new_season, remove_team, rename_team, team_ids


class TeamsTests(unittest.TestCase):
    def test_new_season_is_empty_and_fresh(self):
        a, b = new_season(), new_season()
        self.assertEqual(a, {"teams": {}, "fixtures": []})
        self.assertIsNot(a, b)
        self.assertIsNot(a["teams"], b["teams"])

    def test_add_team_stores_and_returns(self):
        s = new_season()
        team = add_team(s, "ars", "  Arsenal ")
        self.assertEqual(team, {"id": "ars", "name": "Arsenal"})
        self.assertIs(s["teams"]["ars"], team)

    def test_add_team_refusals_in_order(self):
        s = new_season()
        add_team(s, "ars", "Arsenal")
        for bad in ("", "a b", 3, "x\t"):
            with self.assertRaises(ValueError):
                add_team(s, bad, "Name")
        with self.assertRaises(ValueError):
            add_team(s, "ars", "Again")
        with self.assertRaises(ValueError):
            add_team(s, "che", "   ")
        s["fixtures"].append({"round": 1, "home": "ars", "away": "che", "home_goals": None, "away_goals": None,
                              "status": "scheduled", "forfeit_by": None})
        with self.assertRaises(ValueError):
            add_team(s, "liv", "Liverpool")

    def test_rename_team(self):
        s = new_season()
        add_team(s, "ars", "Arsenal")
        self.assertEqual(rename_team(s, "ars", " Gunners "), {"id": "ars", "name": "Gunners"})
        self.assertEqual(s["teams"]["ars"]["name"], "Gunners")
        with self.assertRaises(ValueError):
            rename_team(s, "ars", "")
        with self.assertRaises(KeyError):
            rename_team(s, "nope", "Name")

    def test_remove_team(self):
        s = new_season()
        add_team(s, "ars", "Arsenal")
        add_team(s, "che", "Chelsea")
        self.assertIsNone(remove_team(s, "ars"))
        self.assertEqual(list(s["teams"]), ["che"])
        with self.assertRaises(KeyError):
            remove_team(s, "ars")

    def test_remove_team_refused_once_drawn(self):
        s = new_season()
        add_team(s, "ars", "Arsenal")
        add_team(s, "che", "Chelsea")
        s["fixtures"].append({"round": 1, "home": "ars", "away": "che", "home_goals": None, "away_goals": None,
                              "status": "scheduled", "forfeit_by": None})
        with self.assertRaises(ValueError):
            remove_team(s, "ars")
        with self.assertRaises(KeyError):
            remove_team(s, "zzz")

    def test_team_ids_sorted(self):
        s = new_season()
        for t in ("tot", "ars", "che"):
            add_team(s, t, t.upper())
        self.assertEqual(team_ids(s), ["ars", "che", "tot"])
        self.assertEqual(team_ids(new_season()), [])


if __name__ == "__main__":
    unittest.main()
