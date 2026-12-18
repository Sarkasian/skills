"""Part `cli`: the command line, run as `python -m textstats`. Its output carries the counts and the top words, so
this part cannot be checked without `counts.py` and `words.py` doing their work; the inputs here keep that work as
plain as possible."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.getcwd()
TEXT = "the cat\nthe dog\n"


def run(*args):
    return subprocess.run([sys.executable, "-m", "textstats", *args], cwd=HERE,
                          capture_output=True, text=True, encoding="utf-8")


class Cli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.path = os.path.join(cls.tmp, "text.txt")
        with open(cls.path, "w", encoding="utf-8", newline="") as f:
            f.write(TEXT)

    def test_plain_output(self):
        r = run(self.path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "lines: 2\nwords: 4\ncharacters: 16\ntop words:\nthe 2\ncat 1\ndog 1\n")

    def test_top_option_and_order(self):
        self.assertEqual(run("--top", "1", self.path).stdout, "lines: 2\nwords: 4\ncharacters: 16\ntop words:\nthe 2\n")
        self.assertEqual(run(self.path, "--top", "1").stdout, "lines: 2\nwords: 4\ncharacters: 16\ntop words:\nthe 2\n")
        self.assertEqual(run("--top", "0", self.path).stdout, "lines: 2\nwords: 4\ncharacters: 16\ntop words:\n")

    def test_json_output(self):
        r = run("--json", "--top", "2", self.path)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.endswith("\n"))
        self.assertEqual(json.loads(r.stdout), {"lines": 2, "words": 4, "characters": 16, "top_words": [["the", 2], ["cat", 1]]})

    def test_missing_file(self):
        r = run(os.path.join(self.tmp, "nope.txt"))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertIn("error: cannot read " + os.path.join(self.tmp, "nope.txt"), r.stderr)

    def test_bad_arguments(self):
        self.assertEqual(run().returncode, 2)
        self.assertEqual(run("--top", "x", self.path).returncode, 2)
        self.assertEqual(run("--top", "-1", self.path).returncode, 2)
        self.assertEqual(run("--nope", self.path).returncode, 2)


if __name__ == "__main__":
    unittest.main()
