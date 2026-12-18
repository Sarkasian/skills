"""Writing the live entries to a JSON file."""
import json


def save(store, path):
    now = store.clock()
    data = {key: {"value": value, "expires_at": expires_at}
            for key, (value, expires_at) in store.entries.items() if expires_at is None or now < expires_at}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
