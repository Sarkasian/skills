#!/usr/bin/env python3
"""Check the facts of the research tasks against the offline Wikipedia copy the Pi agent reads.

A research run is scored by a model that is given the answer and, for each listed part, the facts of `parts.json`
(DM-10); a wrong fact marks a right answer wrong in both arms, and nobody sees it. So each research task also holds
`sources.json`: for every fact, the title of the English Wikipedia article that states it and the strings that must be
found in that article's text. This script fetches each page through `wiki.py`, the reader the agent uses (so a fact is
backed only by text the agent could have read), and lists every fact the copy does not back.

The owner runs it on the machine that holds the copy, before `freeze`; a fact it lists is fixed or dropped before the
judged set is frozen, never after (RUNBOOK.md, section 3.3):

    WIKI_URL=<wiki url> python3 dev/atomic-decompose/trial/check_facts.py [--tasks <dir>] [--task <id>]

Exit 0 when every fact is backed, 1 when any is not, 2 on a usage or connection error. A `sources.json` that does not
match its `parts.json` fact for fact is reported but does not fail the check: that is a defect in the repository, and
the self-test catches it too.
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import trial  # noqa: E402
import wiki  # noqa: E402


def normalise(text):
    """Case-folded; one space for any run of whitespace (non-breaking and thin spaces too); `-` for any dash or the
    minus sign. Applied to the page and to every `expect` string alike."""
    return re.sub(r"[\s\u00a0\u2009\u202f]+", " ", re.sub(r"[\u2010-\u2015\u2212]", "-", text)).casefold()


def wiki_fetch():
    """The fetch function for a real copy at WIKI_URL: `title` -> the whole text of the page (every part `wiki open`
    would show), or None when the copy has no such article. Resolves the title as `wiki.cmd_open` does, which prints
    rather than returns, so the steps are repeated here through the same functions."""
    name = wiki.book()

    def fetch(title):
        path = title.strip().replace(" ", "_")
        path = path[:1].upper() + path[1:]
        try:
            page = wiki.get(f"/content/{name}/" + urllib.parse.quote(path))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            near = json.loads(wiki.get("/suggest?" + urllib.parse.urlencode({"content": name, "term": title, "count": 8})))
            same = [s for s in near if s.get("kind") == "path" and s["value"].lower() == title.strip().lower()]
            if not same:
                return None
            page = wiki.get(f"/content/{name}/" + urllib.parse.quote(same[0]["path"]))
        return wiki.text_of(page)[1]

    return fetch


def alternatives(item):
    """An element of `expect`: one string, or a list of strings of which any one suffices."""
    return item if isinstance(item, list) else [item]


def sources_mismatch(parts, sources):
    """How `sources.json` differs from the facts of `parts.json` (same parts, same fact strings), or None."""
    if not isinstance(sources, dict):
        return "the top level is not an object of part id to entries"
    want = {p["id"]: sorted(p["facts"]) for p in parts}
    got = {}
    for pid, entries in sources.items():
        if not isinstance(entries, list) or not all(isinstance(e, dict) and isinstance(e.get("fact"), str) for e in entries):
            return f"part {pid!r}: every entry must be an object with `fact`, `page` and `expect`"
        got[pid] = sorted(e["fact"] for e in entries)
    if set(want) != set(got):
        return (f"parts only in parts.json: {sorted(set(want) - set(got))}; "
                f"parts only in sources.json: {sorted(set(got) - set(want))}")
    for pid in want:
        if want[pid] != got[pid]:
            return (f"part {pid!r}: facts only in parts.json: {[f for f in want[pid] if f not in got[pid]]}; "
                    f"only in sources.json: {[f for f in got[pid] if f not in want[pid]]}")
    return None


def check_task(task, fetch, say=print, pages=None):
    """(backed, not backed): the counts of facts of one research task; one line through `say` for each fact the copy
    does not back. `pages` caches normalised page texts across tasks."""
    tid = task["id"]
    path = os.path.join(task["folder"], "sources.json")
    if not os.path.isfile(path):
        say(f"{tid}: no sources.json (a defect in the repository; the self-test reports it too)")
        return 0, 0
    sources = json.loads(trial.read(path))
    mismatch = sources_mismatch(task["parts"]["parts"], sources)
    if mismatch:
        say(f"{tid}: sources.json does not match parts.json: {mismatch} (a defect in the repository; the self-test reports it too)")
    if not isinstance(sources, dict):
        return 0, 0
    pages = {} if pages is None else pages
    backed = failed = 0
    for pid, entries in sources.items():
        for entry in entries:
            title = str(entry.get("page", "")).strip()
            if title not in pages:
                text = fetch(title)
                pages[title] = None if text is None else normalise(text)
            text = pages[title]
            if text is None:
                failed += 1
                say(f"{tid} {pid}: {entry['fact']} | page not found: {title}")
                continue
            missing = [" or ".join(alternatives(item)) for item in entry.get("expect", [])
                       if not any(normalise(a) in text for a in alternatives(item))]
            if missing:
                failed += 1
                say(f"{tid} {pid}: {entry['fact']} | page {title}: not found: {'; '.join(missing)}")
            else:
                backed += 1
    return backed, failed


def build_parser():
    p = argparse.ArgumentParser(prog="check_facts.py", description="Check the research tasks' facts against the Wikipedia "
                                "copy at WIKI_URL; one line per fact the copy does not back, then a summary.")
    p.add_argument("--tasks", default=trial.TASKS, help="the tasks folder (default: the repository's)")
    p.add_argument("--task", help="one task id; default: every research task under --tasks")
    return p


def main(argv=None, fetch=None, say=print):
    """Exit code. `fetch` is the page fetch (`title` -> text or None); None means the copy at WIKI_URL. The self-test
    passes a fake."""
    args = build_parser().parse_args(argv)
    if fetch is None:
        if not os.environ.get("WIKI_URL"):
            say("check_facts: set WIKI_URL to the address of the Wikipedia copy (what `trial.py run --wiki-url` takes)")
            return 2
        try:
            fetch = wiki_fetch()
        except (OSError, ValueError, SystemExit) as e:  # wiki.book() exits with a message when a search finds nothing
            say(f"check_facts: the Wikipedia copy cannot be read ({e})")
            return 2
    try:
        tasks = [trial.load_task(f) for which in ("judged", "tuning") for f in trial.list_tasks(args.tasks, which)]
    except trial.Refusal as e:
        say(f"check_facts: [{e.code}] {e}")
        return 2
    if args.task:
        tasks = [t for t in tasks if t["id"] == args.task]
        if not tasks:
            say(f"check_facts: no task {args.task!r} under {args.tasks}")
            return 2
    research = [t for t in tasks if t["parts"]["kind"] == "research"]
    if not research:
        say(f"check_facts: no research task under {args.tasks}")
        return 2
    counts, pages = [], {}
    try:
        for task in research:
            counts.append((task["id"], *check_task(task, fetch, say, pages)))
    except (OSError, ValueError) as e:  # the copy is down or answers something else
        say(f"check_facts: the Wikipedia copy cannot be read ({type(e).__name__}: {e})")
        return 2
    say("summary: " + "; ".join(f"{tid}: {backed} backed, {failed} not" for tid, backed, failed in counts))
    return 1 if any(failed for _, _, failed in counts) else 0


if __name__ == "__main__":
    sys.exit(main())
