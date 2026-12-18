"""Part `prefix`: keys, items, count. The store is filled through its `entries` attribute, so only the constructor
of `store.py` is used."""
import unittest

from kvstore.prefix import count, items, keys
from kvstore.store import KVStore

ENTRIES = {"user:2": ("bo", None), "user:10": ("al", None), "item:1": (1, None), "u": (0, None), "User:3": ("cy", None)}


def filled(entries=ENTRIES, now=100.0):
    s = KVStore(clock=lambda: now)
    s.entries.update(entries)
    return s


class Prefix(unittest.TestCase):
    def test_keys_sorted_in_plain_string_order(self):
        s = filled()
        self.assertEqual(keys(s), ["User:3", "item:1", "u", "user:10", "user:2"])
        self.assertEqual(keys(s, "user:"), ["user:10", "user:2"])
        self.assertEqual(keys(s, "u"), ["u", "user:10", "user:2"])
        self.assertEqual(keys(s, "zzz"), [])

    def test_items(self):
        s = filled()
        self.assertEqual([tuple(p) for p in items(s, "user:")], [("user:10", "al"), ("user:2", "bo")])
        self.assertEqual([tuple(p) for p in items(s, "item")], [("item:1", 1)])
        self.assertEqual(items(s, "zzz"), [])
        self.assertEqual(len(items(s)), 5)

    def test_count(self):
        s = filled()
        self.assertEqual(count(s), 5)
        self.assertEqual(count(s, "user:"), 2)
        self.assertEqual(count(s, "zzz"), 0)

    def test_empty_store(self):
        s = KVStore()
        self.assertEqual(keys(s), [])
        self.assertEqual(items(s), [])
        self.assertEqual(count(s), 0)

    def test_expired_keys_are_left_out(self):
        entries = dict(ENTRIES, **{"user:99": ("gone", 105.0), "user:5": ("stays", 200.0)})
        s = filled(entries, now=104.0)
        self.assertEqual(keys(s, "user:"), ["user:10", "user:2", "user:5", "user:99"])
        s = filled(entries, now=105.0)
        self.assertEqual(keys(s, "user:"), ["user:10", "user:2", "user:5"])
        self.assertEqual(count(s, "user:"), 3)
        self.assertEqual([k for k, _ in items(s, "user:")], ["user:10", "user:2", "user:5"])
        self.assertEqual(count(s), 6)


if __name__ == "__main__":
    unittest.main()
