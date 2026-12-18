"""Part `load`: files written by hand in the stated format (never by `save`), read into a store and checked through
its `entries` attribute, so only the constructor of `store.py` is used."""
import json
import os
import tempfile
import unittest

from kvstore.load import load
from kvstore.store import KVStore


class Load(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "kv.json")

    def write(self, data):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_entries_come_back(self):
        self.write({"a": {"value": 1, "expires_at": None}, "b": {"value": {"x": [1, 2]}, "expires_at": None}})
        s = KVStore()
        load(s, self.path)
        self.assertEqual(s.entries, {"a": (1, None), "b": ({"x": [1, 2]}, None)})

    def test_load_replaces_what_was_there(self):
        self.write({"a": {"value": 1, "expires_at": None}})
        s = KVStore()
        s.entries.update({"old": (1, None), "a": ("old value", None)})
        load(s, self.path)
        self.assertEqual(s.entries, {"a": (1, None)})

    def test_expires_at_is_kept(self):
        self.write({"soon": {"value": 1, "expires_at": 1010.0}, "later": {"value": 2, "expires_at": 1100.0},
                    "never": {"value": 3, "expires_at": None}})
        s = KVStore(clock=lambda: 1000.0)
        load(s, self.path)
        self.assertEqual(s.entries, {"soon": (1, 1010.0), "later": (2, 1100.0), "never": (3, None)})

    def test_entries_already_expired_are_dropped(self):
        self.write({"past": {"value": 1, "expires_at": 1999.0}, "now": {"value": 2, "expires_at": 2000.0},
                    "future": {"value": 3, "expires_at": 2001.0}})
        s = KVStore(clock=lambda: 2000.0)
        load(s, self.path)
        self.assertEqual(s.entries, {"future": (3, 2001.0)})

    def test_empty_file_object(self):
        self.write({})
        s = KVStore()
        s.entries["a"] = (1, None)
        load(s, self.path)
        self.assertEqual(s.entries, {})

    def test_missing_file_leaves_the_store_as_it_was(self):
        s = KVStore()
        s.entries["a"] = (1, None)
        with self.assertRaises(FileNotFoundError):
            load(s, os.path.join(os.path.dirname(self.path), "missing.json"))
        self.assertEqual(s.entries, {"a": (1, None)})

    def test_counters_are_not_changed(self):
        self.write({"a": {"value": 1, "expires_at": None}})
        s = KVStore()
        s.sets, s.hits, s.misses, s.deletes = 4, 3, 2, 1
        load(s, self.path)
        self.assertEqual((s.sets, s.hits, s.misses, s.deletes), (4, 3, 2, 1))


if __name__ == "__main__":
    unittest.main()
