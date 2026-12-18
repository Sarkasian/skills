"""Part `delete`: delete and clear. The store is filled and read through its `entries` attribute, so only the
constructor of `store.py` is used."""
import unittest

from kvstore.removal import clear, delete
from kvstore.store import KVStore


def filled(entries, now=1000.0):
    s = KVStore(clock=lambda: now)
    s.entries.update(entries)
    return s


class Delete(unittest.TestCase):
    def test_delete_returns_true_and_removes(self):
        s = filled({"a": (1, None), "b": (2, None)})
        self.assertIs(delete(s, "a"), True)
        self.assertNotIn("a", s.entries)
        self.assertEqual(s.entries["b"], (2, None))
        self.assertEqual(s.deletes, 1)

    def test_delete_absent_returns_false_and_counts_nothing(self):
        s = filled({})
        self.assertIs(delete(s, "a"), False)
        s.entries["a"] = (1, None)
        delete(s, "a")
        self.assertIs(delete(s, "a"), False)
        self.assertEqual(s.deletes, 1)

    def test_delete_expired_returns_false(self):
        s = filled({"gone": (1, 1000.0), "soon": (2, 1000.5)}, now=1000.0)
        self.assertIs(delete(s, "gone"), False)
        self.assertNotIn("gone", s.entries)
        self.assertIs(delete(s, "soon"), True)
        self.assertEqual(s.deletes, 1)

    def test_clear_returns_the_live_count(self):
        s = filled({"a": (1, None), "b": (2, 2000.0), "c": (3, None)})
        self.assertEqual(clear(s), 3)
        self.assertEqual(s.entries, {})
        self.assertEqual(clear(s), 0)
        self.assertEqual(s.deletes, 3)

    def test_clear_counts_live_entries_only_but_removes_all(self):
        s = filled({"live": (1, None), "expired": (2, 999.0), "edge": (3, 1000.0)}, now=1000.0)
        self.assertEqual(clear(s), 1)
        self.assertEqual(s.entries, {})
        self.assertEqual(s.deletes, 1)


if __name__ == "__main__":
    unittest.main()
