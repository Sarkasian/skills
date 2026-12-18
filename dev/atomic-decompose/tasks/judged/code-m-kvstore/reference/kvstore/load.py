"""Replacing the entries with those of a JSON file."""
import json


def load(store, path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    now = store.clock()
    store.entries = {key: (item["value"], item["expires_at"]) for key, item in data.items()
                     if item["expires_at"] is None or now < item["expires_at"]}
