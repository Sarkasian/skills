#!/usr/bin/env python3
"""Observer for the Cursor pair's trials (DM-14, API-8). `prepare` names it in the trial workspace's .cursor/hooks.json
under sessionStart, stop, preCompact and subagentStart, in both arms, as `"<python>" "<this file>" "<trial>/observe.jsonl"`.

Reads Cursor's one JSON event on standard input and appends one line to that file. It answers `{}` and exits 0 whatever
happens: it never speaks to the harness and never fails a hook, so the arms differ in the system alone (DD-13).
Standard library only; Python 3.9."""
import datetime
import json
import sys

EVENTS = {"sessionStart": "start", "stop": "stop", "preCompact": "compact", "subagentStart": "subagent"}


def line(event, at):
    """The DM-14 record of one event. `model`, `cursor_version` and `transcript_path` ride along for the trial record."""
    name = event.get("hook_event_name")
    record = {"at": at, "event": EVENTS.get(name, name), "conversation_id": event.get("conversation_id"),
              "parent_agent_id": event.get("parent_agent_id"), "model": event.get("model"),
              "cursor_version": event.get("cursor_version"), "transcript_path": event.get("transcript_path")}
    if name == "stop":  # the token fields are undocumented (API-8): present as Cursor sent them, else null
        tokens = {k: event.get(k + "_tokens") for k in ("input", "output", "cache_read", "cache_write")}
        record["tokens"] = tokens if any(v is not None for v in tokens.values()) else None
    return record


def main():
    try:
        event = json.loads(sys.stdin.read())
        if not isinstance(event, dict):
            raise ValueError("not an object")
        at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        with open(sys.argv[1], "a", encoding="utf-8") as f:
            f.write(json.dumps(line(event, at)) + "\n")
    except Exception:
        pass
    print("{}")


if __name__ == "__main__":
    main()
