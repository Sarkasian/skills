"""The store: entries, counters, set and get."""
import time


class KVStore:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.entries = {}
        self.sets = 0
        self.hits = 0
        self.misses = 0
        self.deletes = 0

    def _live(self, key):
        """The entry for a live key, or None."""
        entry = self.entries.get(key)
        if entry is None:
            return None
        if entry[1] is not None and self.clock() >= entry[1]:
            return None
        return entry

    def set(self, key, value, ttl=None):
        if not isinstance(key, str):
            raise TypeError(f"key must be a str, not {type(key).__name__}")
        if ttl is not None and ttl <= 0:
            raise ValueError("ttl must be greater than 0")
        expires_at = None if ttl is None else self.clock() + ttl
        self.entries[key] = (value, expires_at)
        self.sets += 1

    def get(self, key, default=None):
        entry = self._live(key)
        if entry is None:
            self.misses += 1
            return default
        self.hits += 1
        return entry[0]

    def __contains__(self, key):
        return self._live(key) is not None

    def __len__(self):
        now = self.clock()
        return sum(1 for _, expires_at in self.entries.values() if expires_at is None or now < expires_at)
