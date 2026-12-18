"""Removing one entry or every entry."""


def delete(store, key):
    entry = store.entries.get(key)
    if entry is None:
        return False
    expires_at = entry[1]
    del store.entries[key]
    if expires_at is not None and store.clock() >= expires_at:
        return False
    store.deletes += 1
    return True


def clear(store):
    now = store.clock()
    live = sum(1 for _, expires_at in store.entries.values() if expires_at is None or now < expires_at)
    store.entries.clear()
    store.deletes += live
    return live
