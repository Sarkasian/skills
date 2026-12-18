"""Part `save`: the JSON file written, read back with `json` alone (never with `load`). The store is filled through
its `entries` attribute, so only the constructor of `store.py` is used."""
import json
import os
import tempfile
import unittest

from kvstore.save import save
from kvstore.store import KVStore


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def filled(entries, now=1000.0):
    s = KVStore(clock=lambda: now)
    s.entries.update(entries)
    return s


class Save(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "kv.json")

    def test_file_format(self):
        s = filled({"a": (1, None), "b": ({"x": [1, 2]}, 1030.0), "c": (None, 1015.0)}, now=1005.0)
        save(s, self.path)
        self.assertEqual(read_json(self.path), {"a": {"value": 1, "expires_at": None},
                                                "b": {"value": {"x": [1, 2]}, "expires_at": 1030.0},
                                                "c": {"value": None, "expires_at": 1015.0}})

    def test_expired_entries_are_not_written(self):
        s = filled({"keep": (1, None), "gone": (2, 1005.0), "edge": (3, 1005.5)}, now=1005.0)
        save(s, self.path)
        self.assertEqual(read_json(self.path), {"keep": {"value": 1, "expires_at": None},
                                                "edge": {"value": 3, "expires_at": 1005.5}})

    def test_empty_store_writes_an_empty_object(self):
        save(KVStore(), self.path)
        self.assertEqual(read_json(self.path), {})

    def test_save_replaces_the_file(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("not json at all, and long enough to leave a tail behind if the file is not truncated\n")
        save(filled({"a": ("caf\u00e9", None)}), self.path)
        self.assertEqual(read_json(self.path), {"a": {"value": "caf\u00e9", "expires_at": None}})

    def test_save_does_not_change_the_store(self):
        s = filled({"a": (1, None), "old": (2, 999.0)})
        s.sets = 2
        save(s, self.path)
        self.assertEqual(s.entries, {"a": (1, None), "old": (2, 999.0)})
        self.assertEqual((s.sets, s.hits, s.misses, s.deletes), (2, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
