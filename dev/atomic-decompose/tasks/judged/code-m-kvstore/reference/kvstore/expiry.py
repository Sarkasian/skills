"""Time left on an entry, and purging expired ones."""


def ttl(store, key):
    entry = store.entries.get(key)
    if entry is None:
        raise KeyError(key)
    expires_at = entry[1]
    if expires_at is None:
        return None
    left = expires_at - store.clock()
    if left <= 0:
        raise KeyError(key)
    return left


def purge(store):
    now = store.clock()
    expired = [key for key, (_, expires_at) in store.entries.items() if expires_at is not None and now >= expires_at]
    for key in expired:
        del store.entries[key]
    return len(expired)
