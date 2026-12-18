"""Part `write`: set_value, remove, remove_section, dump, save on dicts built by hand, so no parsing is needed."""
import os
import tempfile
import unittest

from simpleconf.writing import dump, remove, remove_section, save, set_value


class Write(unittest.TestCase):
    def test_dump_format(self):
        c = {"server": {"host": "localhost", "port": "8080", "empty": ""}, "paths": {"data": "/x"}}
        self.assertEqual(dump(c), "[server]\nhost = localhost\nport = 8080\nempty =\n\n[paths]\ndata = /x\n")

    def test_dump_of_empty_and_of_empty_section(self):
        self.assertEqual(dump({}), "")
        self.assertEqual(dump({"a": {}}), "[a]\n")
        self.assertEqual(dump({"a": {}, "b": {"k": "v"}}), "[a]\n\n[b]\nk = v\n")

    def test_set_value_new_section_new_key_existing_key(self):
        c = {"a": {"x": "1", "y": "2"}}
        set_value(c, "a", "x", "changed")
        set_value(c, "a", "z", 3)
        set_value(c, "b", "k", "  padded  ")
        self.assertEqual(c, {"a": {"x": "changed", "y": "2", "z": "3"}, "b": {"k": "padded"}})
        self.assertEqual(list(c), ["a", "b"])
        self.assertEqual(list(c["a"]), ["x", "y", "z"])

    def test_remove(self):
        c = {"a": {"x": "1", "y": "2"}}
        self.assertIs(remove(c, "a", "x"), True)
        self.assertIs(remove(c, "a", "x"), False)
        self.assertIs(remove(c, "nowhere", "x"), False)
        self.assertEqual(c, {"a": {"y": "2"}})
        self.assertIs(remove(c, "a", "y"), True)
        self.assertEqual(c, {"a": {}})

    def test_remove_section(self):
        c = {"a": {"x": "1"}, "b": {"y": "2"}}
        self.assertIs(remove_section(c, "a"), True)
        self.assertIs(remove_section(c, "a"), False)
        self.assertEqual(c, {"b": {"y": "2"}})

    def test_save_writes_the_dump(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "out.conf")
        with open(path, "w", encoding="utf-8") as f:
            f.write("old content that must go\n")
        save({"a": {"name": "caf\u00e9"}}, path)
        with open(path, encoding="utf-8", newline="") as f:
            self.assertEqual(f.read(), "[a]\nname = caf\u00e9\n")


if __name__ == "__main__":
    unittest.main()
