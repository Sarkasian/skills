"""Live keys by prefix."""


def _live_items(store, prefix):
    now = store.clock()
    return sorted((key, value) for key, (value, expires_at) in store.entries.items()
                  if key.startswith(prefix) and (expires_at is None or now < expires_at))


def keys(store, prefix=""):
    return [key for key, _ in _live_items(store, prefix)]


def items(store, prefix=""):
    return _live_items(store, prefix)


def count(store, prefix=""):
    return len(_live_items(store, prefix))
