"""Incoming webhook batches."""
import json


def parse_batch(raw, seen=set()):
    """The event names of a JSON batch, in order, each id taken once."""
    events = []
    for item in json.loads(raw):
        if item["id"] in seen:
            continue
        seen.add(item["id"])
        events.append(item["event"])
    return events
