"""Part `expiry`: ttl and purge. The store is filled and read through its `entries` attribute, so only the
constructor of `store.py` is used."""
import unittest

from kvstore.expiry import purge, ttl
from kvstore.store import KVStore


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class Expiry(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.s = KVStore(clock=self.clock)

    def test_ttl_counts_down(self):
        self.s.entries["a"] = (1, 1010.0)
        self.assertEqual(ttl(self.s, "a"), 10)
        self.clock.t = 1004
        self.assertEqual(ttl(self.s, "a"), 6)
        self.clock.t = 1009.5
        self.assertEqual(ttl(self.s, "a"), 0.5)

    def test_ttl_of_a_permanent_entry_is_none(self):
        self.s.entries["b"] = (1, None)
        self.assertIsNone(ttl(self.s, "b"))
        self.clock.t = 10 ** 9
        self.assertIsNone(ttl(self.s, "b"))

    def test_ttl_raises_for_absent_or_expired(self):
        self.s.entries["a"] = (1, 1010.0)
        with self.assertRaises(KeyError):
            ttl(self.s, "nope")
        self.clock.t = 1010
        with self.assertRaises(KeyError):
            ttl(self.s, "a")
        self.clock.t = 2000
        with self.assertRaises(KeyError):
            ttl(self.s, "a")

    def test_purge(self):
        self.s.entries.update({"a": (1, 1005.0), "b": (2, 1005.0), "c": (3, 1050.0), "d": (4, None)})
        self.assertEqual(purge(self.s), 0)
        self.assertEqual(len(self.s.entries), 4)
        self.clock.t = 1005
        self.assertEqual(purge(self.s), 2)
        self.assertEqual(set(self.s.entries), {"c", "d"})
        self.assertEqual(purge(self.s), 0)
        self.clock.t = 1050
        self.assertEqual(purge(self.s), 1)
        self.assertEqual(self.s.entries, {"d": (4, None)})

    def test_purge_of_empty_store(self):
        self.assertEqual(purge(self.s), 0)

    def test_purge_leaves_counters_alone(self):
        self.s.entries["a"] = (1, 999.0)
        purge(self.s)
        self.assertEqual((self.s.sets, self.s.hits, self.s.misses, self.s.deletes), (0, 0, 0, 0))

    def test_float_moments(self):
        self.clock.t = 0.7
        self.s.entries["a"] = (1, 0.75)
        self.assertAlmostEqual(ttl(self.s, "a"), 0.05)
        self.clock.t = 0.75
        with self.assertRaises(KeyError):
            ttl(self.s, "a")
        self.assertEqual(purge(self.s), 1)


if __name__ == "__main__":
    unittest.main()
