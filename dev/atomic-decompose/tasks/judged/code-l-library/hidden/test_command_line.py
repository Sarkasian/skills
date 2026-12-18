"""Part `command-line`: the command line, run as `python -m library`. It loads, applies a command and saves, so this part
cannot be checked without `load.py`, `save.py` and the modules a command calls: `books.py` (add-book), `members.py`
(add-member), and for `lend` also `limits.py`, `due.py`, `loans.py` and `history.py`. The commands used here are the
plainest ones, and the files are read back with `json` alone."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.getcwd()


def run(*args):
    return subprocess.run([sys.executable, "-m", "library", *args], cwd=HERE, capture_output=True, text=True, encoding="utf-8")


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "lib.json")
        self.base = ("--file", self.path, "--today", "2024-03-04")

    def read(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_add_book_creates_the_file(self):
        r = run(*self.base, "add-book", "b1", "Dune", "Frank Herbert", "1965", "2")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "added book b1\n", ""))
        self.assertEqual(self.read(), {"books": {"b1": {"id": "b1", "title": "Dune", "author": "Frank Herbert", "year": 1965, "copies": 2}},
                                       "members": {}, "loans": [], "reservations": [], "fines": {}, "history": []})
        r = run(*self.base, "add-book", "b2", "Emma", "Jane Austen", "1815")
        self.assertEqual((r.returncode, r.stdout), (0, "added book b2\n"))
        self.assertEqual(sorted(self.read()["books"]), ["b1", "b2"])
        self.assertEqual(self.read()["books"]["b2"]["copies"], 1)

    def test_add_member_joins_today(self):
        r = run(*self.base, "add-member", "m1", "Ann Lee")
        self.assertEqual((r.returncode, r.stdout), (0, "added member m1\n"))
        self.assertEqual(self.read()["members"], {"m1": {"id": "m1", "name": "Ann Lee", "joined": "2024-03-04"}})

    def test_lend_sets_the_due_date_and_records_history(self):
        run(*self.base, "add-book", "b1", "Dune", "Frank Herbert", "1965")
        run(*self.base, "add-member", "m1", "Ann Lee")
        r = run(*self.base, "lend", "b1", "m1")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "lent b1 to m1, due 2024-03-18\n", ""))
        data = self.read()
        self.assertEqual(data["loans"], [{"book": "b1", "member": "m1", "out": "2024-03-04", "due": "2024-03-18", "returned": None}])
        self.assertEqual(data["history"], [{"when": "2024-03-04", "kind": "lend", "book": "b1", "member": "m1"}])
        r = run("--file", self.path, "--today", "2024-03-02", "lend", "b1", "m1")  # a Saturday, and the book is out
        self.assertEqual(r.returncode, 1)

    def test_errors_exit_1_and_write_nothing(self):
        run(*self.base, "add-book", "b1", "Dune", "Frank Herbert", "1965")
        before = self.read()
        r = run(*self.base, "lend", "b1", "m9")
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertTrue(r.stderr.startswith("error: unknown member"), r.stderr)
        r = run(*self.base, "add-book", "b1", "Again", "Someone", "2000")
        self.assertEqual((r.returncode, r.stdout), (1, ""))
        self.assertTrue(r.stderr.startswith("error: "), r.stderr)
        self.assertEqual(self.read(), before)

    def test_usage_errors_exit_2(self):
        self.assertEqual(run().returncode, 2)
        self.assertEqual(run("--file", self.path, "add-book", "b1", "T", "A", "2000").returncode, 2)
        self.assertEqual(run("--today", "2024-03-04", "add-book", "b1", "T", "A", "2000").returncode, 2)
        self.assertEqual(run(*self.base).returncode, 2)
        self.assertEqual(run(*self.base, "burn", "b1").returncode, 2)
        self.assertEqual(run(*self.base, "add-book", "b1", "T", "A", "MCMLXV").returncode, 2)
        self.assertEqual(run(*self.base, "add-book", "b1", "T").returncode, 2)
        self.assertEqual(run("--file", self.path, "--today", "2024-02-30", "add-member", "m1", "Ann").returncode, 2)
        self.assertEqual(run("--file", self.path, "--today", "yesterday", "add-member", "m1", "Ann").returncode, 2)
        self.assertFalse(os.path.exists(self.path))


if __name__ == "__main__":
    unittest.main()
