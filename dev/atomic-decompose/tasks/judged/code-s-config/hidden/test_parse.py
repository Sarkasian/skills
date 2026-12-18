"""Part `parse`: parse and load, checked on the returned dict alone."""
import os
import tempfile
import unittest

from simpleconf.parsing import load, parse

TEXT = """# a comment
; another

[server]
host = localhost
port=8080
empty =

[paths]
data = /var/lib/example
host = other

[server]
host = example.org
timeout = 30
"""


class Parse(unittest.TestCase):
    def test_sections_in_order_of_first_appearance(self):
        self.assertEqual(list(parse(TEXT)), ["server", "paths"])

    def test_keys_in_order_and_duplicate_keeps_first_position_last_value(self):
        c = parse(TEXT)
        self.assertEqual(list(c["server"]), ["host", "port", "empty", "timeout"])
        self.assertEqual(c["server"]["host"], "example.org")
        self.assertEqual(list(c["paths"]), ["data", "host"])

    def test_values_are_trimmed_strings(self):
        c = parse(TEXT)
        self.assertEqual(c["server"]["port"], "8080")
        self.assertEqual(c["server"]["empty"], "")
        self.assertEqual(c["paths"]["data"], "/var/lib/example")
        self.assertEqual(parse("[a]\n  k  =  v with = sign  \n"), {"a": {"k": "v with = sign"}})

    def test_names_are_case_sensitive(self):
        self.assertEqual(parse("[A]\nK = 1\n[a]\nk = 2\n"), {"A": {"K": "1"}, "a": {"k": "2"}})

    def test_empty_text_and_empty_section(self):
        self.assertEqual(parse(""), {})
        self.assertEqual(parse("[only]\n"), {"only": {}})
        self.assertEqual(parse("# just a comment"), {})

    def test_errors_name_the_line(self):
        for text, line in (("k = v\n[a]\n", 1), ("[a]\nx = 1\n[]\n", 3), ("[a]\n\n = v\n", 3), ("[a]\nnot a key line\n", 2),
                           ("# c\n[a]\n\n\nwhat\n", 5)):
            with self.assertRaises(ValueError, msg=repr(text)) as cm:
                parse(text)
            self.assertIn(str(line), str(cm.exception), repr(text))

    def test_load_reads_a_file(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "x.conf")
        with open(path, "w", encoding="utf-8") as f:
            f.write("[a]\nname = caf\u00e9\n")
        self.assertEqual(load(path), {"a": {"name": "caf\u00e9"}})


if __name__ == "__main__":
    unittest.main()
