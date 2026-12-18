"""Usage statistics of a store."""


def stats(store):
    return {"keys": len(store), "sets": store.sets, "hits": store.hits, "misses": store.misses, "deletes": store.deletes}
