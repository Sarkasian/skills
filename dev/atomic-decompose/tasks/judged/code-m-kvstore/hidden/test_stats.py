"""Part `stats`: the dict built from the store's counters and live count. The store is filled through its
`entries` attribute and its counters are set directly, so only the constructor of `store.py` is used."""
import unittest

from kvstore.stats import stats
from kvstore.store import KVStore


class Stats(unittest.TestCase):
    def test_fresh_store(self):
        self.assertEqual(stats(KVStore()), {"keys": 0, "sets": 0, "hits": 0, "misses": 0, "deletes": 0})

    def test_counters_are_reported(self):
        s = KVStore()
        s.sets, s.hits, s.misses, s.deletes = 7, 5, 3, 2
        s.entries.update({"a": (1, None), "b": (2, None)})
        st = stats(s)
        self.assertEqual(st, {"keys": 2, "sets": 7, "hits": 5, "misses": 3, "deletes": 2})
        self.assertTrue(all(isinstance(v, int) for v in st.values()))

    def test_keys_counts_live_entries_only(self):
        s = KVStore(clock=lambda: 100.0)
        s.entries.update({"live": (1, None), "later": (2, 100.5), "gone": (3, 100.0), "past": (4, 50.0)})
        self.assertEqual(stats(s)["keys"], 2)

    def test_stats_changes_nothing(self):
        s = KVStore(clock=lambda: 100.0)
        s.sets = 1
        s.entries.update({"a": (1, None), "gone": (3, 90.0)})
        stats(s)
        self.assertEqual((s.sets, s.hits, s.misses, s.deletes), (1, 0, 0, 0))
        self.assertEqual(s.entries["a"], (1, None))


if __name__ == "__main__":
    unittest.main()
