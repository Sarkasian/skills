# Key-value store with expiry

Write a Python package `kvstore` in this folder: an in-memory store of values under string keys, where an entry can be given a time to live, and which can be saved to and loaded from a JSON file and reports statistics on its use. Standard library only, Python 3.9 or later. One process, one thread: no locking is needed.

There is no user to ask. Where this text leaves something open, decide for yourself and keep to your decision.

## Layout

The package folder `kvstore/` is already here with an empty `__init__.py`. The store itself is a class in one module; everything else is a function in a module of its own, taking the store as its first argument:

- `kvstore/store.py` holds the class `KVStore` with `set`, `get`, `in` and `len`.
- `kvstore/removal.py` holds `delete(store, key)` and `clear(store)`.
- `kvstore/expiry.py` holds `ttl(store, key)` and `purge(store)`.
- `kvstore/prefix.py` holds `keys(store, prefix="")`, `items(store, prefix="")` and `count(store, prefix="")`.
- `kvstore/save.py` holds `save(store, path)`.
- `kvstore/load.py` holds `load(store, path)`.
- `kvstore/stats.py` holds `stats(store)`.

Each is imported from its module: `from kvstore.store import KVStore`, `from kvstore.prefix import keys`, and so on.

## The store and its attributes

`KVStore(clock=time.time)` makes an empty store. `clock` is a function of no arguments that returns the current time as a number of seconds; the default is `time.time`. Every operation that needs to know the time calls the store's clock and never anything else, so that a store made with a stand-in clock behaves exactly as one with the real clock would at those times.

The store keeps its state in these attributes, which the functions in the other modules read and change directly:

- `store.clock`: the clock function given.
- `store.entries`: a dict that maps each key to a tuple `(value, expires_at)`, where `expires_at` is the moment the entry expires as a number, or `None` for an entry that never expires. An expired entry may stay in `entries` until something removes it; every operation treats it as absent (see Expiry).
- `store.sets`, `store.hits`, `store.misses`, `store.deletes`: integer counters, all 0 when the store is made and never reset (see Statistics).

## Setting and getting

- `store.set(key, value, ttl=None)` stores `value` under `key`. `key` must be a `str`; anything else raises `TypeError`. `value` is anything the `json` module can write: strings, numbers, booleans, `None`, lists and dicts of such values. `ttl` is `None`, for an entry that never expires, or a number of seconds greater than 0; a `ttl` of 0 or less raises `ValueError`, and nothing is stored. The entry's `expires_at` is `clock()` at the time of the `set` plus `ttl`, or `None`. Setting a key that exists replaces its value and its expiry: the new `ttl` counts from now, and `ttl=None` makes the entry permanent even if it had an expiry before. Every `set` that stores something adds 1 to `store.sets`.
- `store.get(key, default=None)` returns the stored value, or `default` when the key is absent or its entry has expired. A `get` that finds a live entry adds 1 to `store.hits`; one that does not adds 1 to `store.misses`.
- `key in store` is `True` when the key has a live entry. `len(store)` is the number of live entries.

## Expiry

An entry is expired once `clock()` is at or after its `expires_at`. An expired entry behaves as absent in every operation: `get` gives the default, `in` is `False`, `len`, `keys`, `items`, `count`, `delete`, `save` and `stats` do not see it, and setting the key again makes a fresh entry.

- `ttl(store, key)` returns the number of seconds left before the entry expires (its `expires_at` minus `clock()`), or `None` for a live entry that never expires. It raises `KeyError` when the key is absent or expired.
- `purge(store)` removes every expired entry that is still in `entries` and returns how many it removed. It is the only operation whose result depends on whether expired entries are still held: whether other operations drop an expired entry when they notice it or leave it for `purge` is your choice.

## Deleting

- `delete(store, key)` removes the entry and returns `True`, adding 1 to `store.deletes`; it returns `False` and counts nothing when the key is absent or expired.
- `clear(store)` removes every entry, live or expired, leaving `entries` empty, and returns the number of live entries it removed; that number is added to `store.deletes`.

## Keys by prefix

- `keys(store, prefix="")` returns the live keys that start with `prefix` as a list sorted in plain string order. With the default prefix every live key is returned.
- `items(store, prefix="")` returns `(key, value)` tuples for those keys, in the same order.
- `count(store, prefix="")` returns how many such keys there are.

## Saving

`save(store, path)` writes the live entries to the file at `path` as UTF-8 JSON, replacing what was there. The file holds one JSON object that maps each key to an object with two members: `"value"`, the stored value, and `"expires_at"`, the entry's `expires_at` as a number, or `null` for an entry that never expires. Expired entries are not written. Saving changes nothing in the store.

## Loading

`load(store, path)` reads a file of the format above and replaces everything in `entries` with the file's entries, dropping any entry whose `expires_at` is at or before `clock()` now; an entry's `expires_at` is kept as it is, so the entry expires at the same clock time it would have in the store that saved it. A file that does not exist raises `FileNotFoundError` and leaves the store as it was. The counters are not changed by loading.

## Statistics

`stats(store)` returns a dict with exactly these keys and integer values:

- `"keys"`: the number of live entries, the same as `len(store)`.
- `"sets"`: `store.sets`, how many times `set` stored something.
- `"hits"`: `store.hits`, how many `get` calls found a live entry.
- `"misses"`: `store.misses`, how many `get` calls found none.
- `"deletes"`: `store.deletes`, how many entries `delete` and `clear` removed.
