"""Part `set-get`: the store's attributes, set, get, `in`, len, and the sets/hits/misses counters."""
import unittest

from kvstore.store import KVStore


class SetGet(unittest.TestCase):
    def test_fresh_store(self):
        s = KVStore(clock=lambda: 7)
        self.assertEqual(s.entries, {})
        self.assertEqual((s.sets, s.hits, s.misses, s.deletes), (0, 0, 0, 0))
        self.assertEqual(s.clock(), 7)
        self.assertEqual(len(s), 0)

    def test_set_then_get(self):
        s = KVStore()
        s.set("a", 1)
        s.set("b", "two")
        s.set("c", [1, {"x": None}])
        self.assertEqual(s.get("a"), 1)
        self.assertEqual(s.get("b"), "two")
        self.assertEqual(s.get("c"), [1, {"x": None}])
        self.assertEqual(s.entries["a"], (1, None))

    def test_set_records_the_expiry_moment(self):
        t = [1000.0]
        s = KVStore(clock=lambda: t[0])
        s.set("a", 1, ttl=10)
        t[0] = 1005.0
        s.set("b", 2, ttl=0.5)
        self.assertEqual(s.entries, {"a": (1, 1010.0), "b": (2, 1005.5)})

    def test_get_default_for_absent_key(self):
        s = KVStore()
        self.assertIsNone(s.get("nope"))
        self.assertEqual(s.get("nope", "d"), "d")

    def test_set_replaces_value_and_expiry(self):
        t = [1000.0]
        s = KVStore(clock=lambda: t[0])
        s.set("a", 1, ttl=10)
        s.set("a", 2)
        self.assertEqual(s.entries["a"], (2, None))
        s.set("a", 3, ttl=5)
        self.assertEqual(s.entries["a"], (3, 1005.0))
        self.assertEqual(s.get("a"), 3)
        self.assertEqual(len(s), 1)

    def test_contains_and_len(self):
        s = KVStore()
        self.assertEqual(len(s), 0)
        self.assertNotIn("a", s)
        s.set("a", 1)
        s.set("b", 2)
        self.assertIn("a", s)
        self.assertNotIn("c", s)
        self.assertEqual(len(s), 2)

    def test_expired_entries_are_absent(self):
        t = [1000.0]
        s = KVStore(clock=lambda: t[0])
        s.set("a", 1, ttl=10)
        s.set("b", 2)
        t[0] = 1009.9
        self.assertEqual(s.get("a"), 1)
        self.assertIn("a", s)
        t[0] = 1010.0
        self.assertIsNone(s.get("a"))
        self.assertEqual(s.get("a", "d"), "d")
        self.assertNotIn("a", s)
        self.assertEqual(len(s), 1)
        self.assertEqual(s.get("b"), 2)
        s.set("a", 5, ttl=1)
        self.assertEqual(s.get("a"), 5)

    def test_stored_values_may_be_falsy(self):
        s = KVStore()
        s.set("zero", 0)
        s.set("none", None)
        s.set("empty", "")
        self.assertEqual(s.get("zero", "d"), 0)
        self.assertIsNone(s.get("none", "d"))
        self.assertEqual(s.get("empty", "d"), "")
        self.assertIn("none", s)

    def test_key_must_be_a_str(self):
        s = KVStore()
        with self.assertRaises(TypeError):
            s.set(1, "x")
        with self.assertRaises(TypeError):
            s.set(None, "x")
        self.assertEqual(s.entries, {})

    def test_bad_ttl_stores_nothing(self):
        s = KVStore()
        for ttl in (0, -1):
            with self.assertRaises(ValueError):
                s.set("a", 1, ttl=ttl)
        self.assertNotIn("a", s)
        self.assertEqual(s.sets, 0)
        s.set("a", 1, ttl=10)
        self.assertEqual(s.get("a"), 1)

    def test_counters(self):
        t = [100.0]
        s = KVStore(clock=lambda: t[0])
        s.set("a", 1)
        s.set("b", 2, ttl=5)
        s.set("a", 3)
        s.get("a")
        s.get("b")
        s.get("nope")
        s.get("nope", "d")
        t[0] = 105.0
        s.get("b")
        self.assertEqual((s.sets, s.hits, s.misses, s.deletes), (3, 2, 3, 0))


if __name__ == "__main__":
    unittest.main()
