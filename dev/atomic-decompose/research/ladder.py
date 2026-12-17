#!/usr/bin/env python3
"""A ladder for the baselines: the same table to fill at rising sizes, graded by a program (PARE-BACK.md section 24).

  python3 ladder.py check                     the parts tested without a model or Docker
  python3 ladder.py gold --wiki-url http://<address>:<port>     build the list and its answers from the Wikipedia copy
  python3 ladder.py run closed|bare|skill --base-url http://<address>:<port>/v1 --model <name> --context <tokens> \\
      --pi <version> [--wiki-url http://<address>:<port>] [--times 2] [--rungs 10,50,200] [--minutes 10,30,90]
  python3 ladder.py summary                   the score of every run and rung, and how far two like runs are apart
  python3 ladder.py mock                      a stand-in model, to prove the harness for nothing

The agent gets N titles of Wikipedia articles about people and writes /work/table.csv with each one's year of birth
and of death. The rungs are nested: the 10 are the first 10 of the 50, and so on, so a fall from one rung to the next
comes from size and not from harder names.

  closed   no `wiki` command and no way to the Wikipedia copy: what the model's memory alone gives
  bare     `wiki search` and `wiki open`: what an agent with the source gives, and where it breaks
  skill    as bare, told to use atomic-decompose. Run it only at the rungs where bare falls.

`gold` reads the answers from the same copy the agent reads, so every answer can be found there. It keeps a person
only where the opening sentence of the page gives both years without doubt, which leaves pages with an unusual
opening out: the kept set is a little easier than Wikipedia as a whole. Check the sample it prints by hand.
"""
import argparse
import csv
import datetime
import glob
import hashlib
import html
import http.server
import io
import json
import os
import random
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import research  # noqa: E402  the sealed network, and through it bench, probes and wiki
from research import bench, probes, wiki, docker  # noqa: E402

ARMS = ("closed", "bare", "skill")
RUNGS = (10, 50, 200)
MINUTES = {"closed": (5, 5, 5), "bare": (10, 30, 90), "skill": (10, 30, 90)}
LISTS = ("List of astronomers",)
BORN = (1800, 1899)
BRIEF = """Fill in a table.

`/work/titles.txt` holds {n} titles of English Wikipedia articles, one per line. Each is about a person who has died.
Write `/work/table.csv` with the header `title,born,died` and one row per title: the title exactly as it is in the
file (in double quotes if it holds a comma), the year of birth and the year of death, each as a number like 1850.

## How to work

- {source}
- The score is the share of all {cells} year cells that are right. Also reported: how many of the cells you filled
  in are right. An empty cell is not right.
- You have {minutes:.0f} minutes. What is in `table.csv` when the time is up is what is graded, so write rows to the
  file as you go.
- {alone}
"""
SOURCES = {
    "closed": "You have no source: there is no network and no copy of Wikipedia. Answer from what you know.",
    "bare": "Your only source is an offline copy of English Wikipedia. `wiki search \"<words>\"` finds pages and "
            "`wiki open \"<page title>\"` prints one; a long page comes in parts (`--part N`). There is no other network.",
}
SOURCES["skill"] = SOURCES["bare"]
YEAR = re.compile(r"(?<!\d)(1\d{3})(?!\d)")


def home_of(a):
    return os.path.join(os.path.abspath(os.path.expanduser(a.home)), "ladder")


def gold_path(a):
    return os.path.join(home_of(a), "gold.json")


# ------------------------------------------------------------------ gold

def years(text):
    """(born, died, opening) from the opening sentence of a page as `wiki open` prints it, or None when there is any
    doubt: no bracket with two sides, more than one year on a side, or a life that cannot be."""
    line = next((x for x in text.split("\n") if len(x) > 40 and x[0] not in "#|"), "")
    depth, start, group = 0, None, None
    for k, c in enumerate(line[:400]):  # the first bracket of the sentence, with what is nested in it
        if c == "(":
            depth, start = depth + 1, k if depth == 0 else start
        elif c == ")" and depth:
            depth -= 1
            if depth == 0:
                group = line[start + 1:k]
                break
    if not group:
        return None
    sides = re.split(r"\s[–—-]\s|–|—", re.sub(r"\[[^\]]*\]|\([^)]*\)", "", group))
    found = [YEAR.findall(s) for s in sides]
    if len(sides) != 2 or any(len(f) != 1 for f in found):
        return None
    born, died = int(found[0][0]), int(found[1][0])
    return (born, died, line[:200]) if 15 <= died - born <= 110 else None


def links(page):
    """The article titles a list page links to, in order, each once."""
    out = {}
    for href in re.findall(r'<a\s[^>]*href="([^"#]+)[^"]*"', page):
        path = urllib.parse.unquote(html.unescape(href))
        path = path[2:] if path.startswith("./") else path
        if "/" in path or ":" in path or path.startswith("List_of"):
            continue  # another site, a namespace (File:, Category:), or a way up the tree
        out.setdefault(path, None)
    return list(out)


def order(title):
    return hashlib.sha256(title.encode()).hexdigest()  # fixed and unrelated to fame or the alphabet


def cmd_gold(a):
    os.environ["WIKI_URL"] = a.wiki_url
    name = wiki.book()
    fetch = lambda path: wiki.get(f"/content/{name}/" + urllib.parse.quote(path))  # noqa: E731
    paths = []
    for title in a.lists:
        try:
            paths += links(fetch(title.replace(" ", "_")))
        except urllib.error.HTTPError as e:
            sys.exit(f"the list page {title!r} is not in the copy ({e.code}); name another with --lists")
    paths = sorted(dict.fromkeys(paths), key=order)
    rows, tried, why = [], 0, {"no page": 0, "years not read without doubt": 0, "born outside the range": 0,
                               "title is not its address": 0}
    for path in paths:
        if len(rows) >= a.want:
            break
        tried += 1
        try:
            title, text = wiki.text_of(fetch(path))
        except (urllib.error.HTTPError, OSError):
            why["no page"] += 1
            continue
        got = years(text)
        if not got:
            why["years not read without doubt"] += 1
        elif not BORN[0] <= got[0] <= BORN[1]:
            why["born outside the range"] += 1
        elif title.replace(" ", "_") != path:  # the agent is given the title and must reach the page with it
            why["title is not its address"] += 1
        else:
            rows.append({"title": title, "born": got[0], "died": got[1], "opening": got[2]})
        if tried % 100 == 0:
            print(f"   {tried} pages read, {len(rows)} kept", flush=True)
    if len(rows) < a.want:
        sys.exit(f"only {len(rows)} of {len(paths)} linked pages can be used, {a.want} are wanted: {why}. "
                 "Name more list pages with --lists")
    os.makedirs(home_of(a), exist_ok=True)
    gold = {"book": name, "lists": list(a.lists), "born": BORN, "built_at": bench.now(), "linked": len(paths),
            "read": tried, "left_out": why, "rows": rows}
    with open(gold_path(a), "w", encoding="utf-8") as f:
        json.dump(gold, f, indent=1, ensure_ascii=False)
    print(f"{gold_path(a)}: {len(rows)} people from {tried} pages read ({len(paths)} linked). Left out: {why}")
    print("\nCheck these 20 by hand: do the two years stand in the opening as read?\n")
    for r in random.Random(0).sample(rows, min(20, len(rows))):
        print(f"   {r['born']}  {r['died']}  {r['opening']}")
    return 0


def load_gold(a):
    if not os.path.isfile(gold_path(a)):
        sys.exit(f"{gold_path(a)} is missing: build it first with `ladder.py gold --wiki-url ...`")
    return json.load(open(gold_path(a), encoding="utf-8"))


# ------------------------------------------------------------------ grade

def grade(table, rows):
    """What `table` (the text of table.csv) gets right of `rows` (the gold of one rung)."""
    said = {}
    for cells in csv.reader(io.StringIO(table)):
        if len(cells) >= 1 and cells[0].strip():
            cell = lambda k: int(cells[k]) if len(cells) > k and re.fullmatch(r"\s*\d{3,4}\s*", cells[k]) else None  # noqa: E731
            said.setdefault(cells[0].strip().replace("_", " "), (cell(1), cell(2)))  # the first row of a title counts
    right = filled = present = 0
    for r in rows:
        got = said.get(r["title"])
        present += got is not None
        for mine, true in zip(got or (None, None), (r["born"], r["died"])):
            filled += mine is not None
            right += mine == true
    cells = 2 * len(rows)
    return {"cells": cells, "right": right, "filled": filled, "rows_present": present,
            "score": round(100 * right / cells, 1), "of_filled": round(100 * right / filled, 1) if filled else None}


# ------------------------------------------------------------------ run

def run_rung(a, arm, rows, minutes, image, net, out):
    stage = os.path.join(out, "in")
    base = urllib.parse.urlsplit(a.base_url)
    probes.put(stage, {"titles.txt": "".join(r["title"] + "\n" for r in rows),
                       "models.json": json.dumps({"providers": {"harbor-endpoint": {
                           "baseUrl": "http://gate:8001" + base.path, "apiKey": "$OPENAI_API_KEY", "api": "openai-completions",
                           "models": [{"id": a.model, "contextWindow": a.context}]}}})})
    prompt = BRIEF.format(n=len(rows), cells=2 * len(rows), minutes=minutes, source=SOURCES[arm], alone=probes.ALONE)
    prompt += "\n" + probes.USE + "\n" if arm == "skill" else ""
    env = dict(os.environ)
    env.setdefault("OPENAI_API_KEY", "none")
    cid = docker("run", "-d", "--network", net, "-e", "OPENAI_API_KEY", *([] if arm == "closed" else ["-e", "WIKI_URL=http://gate:8002"]),
                 "--entrypoint", "sleep", image, "infinity", env=env).stdout.strip()
    if not cid:
        sys.exit("the container did not start: is Docker running?")
    record = {"rung": len(rows), "arm": arm, "at": bench.now(), "limit_minutes": minutes}
    try:
        docker("exec", cid, "mkdir", "-p", probes.WORK, "/probe/sessions")
        docker("cp", os.path.join(stage, "titles.txt"), f"{cid}:{probes.WORK}/titles.txt")
        docker("cp", os.path.join(stage, "models.json"), f"{cid}:/tmp/harbor-pi-agent/models.json")
        if arm != "closed":
            docker("cp", os.path.join(HERE, "wiki.py"), f"{cid}:/usr/local/bin/wiki")
            docker("exec", cid, "chmod", "+x", "/usr/local/bin/wiki")
        if arm == "skill":
            docker("exec", cid, "mkdir", "-p", f"{probes.AD_HOME}/atomic-decompose")
            docker("cp", os.path.join(bench.SKILL, "."), f"{cid}:{probes.AD_HOME}/atomic-decompose")
        t = time.monotonic()
        record["ended"] = probes.pi(cid, a.model, prompt, minutes)
        record["minutes"] = round((time.monotonic() - t) / 60, 1)
        docker("cp", f"{cid}:{probes.WORK}", os.path.join(out, "work"), timeout=300)
        docker("cp", f"{cid}:/probe", os.path.join(out, "agent"), timeout=300)
    finally:
        docker("rm", "-f", cid)
        table = os.path.join(out, "work", "table.csv")
        text = open(table, encoding="utf-8", errors="replace").read() if os.path.isfile(table) else ""
        sessions = [bench.read_jsonl(p) for p in sorted(glob.glob(os.path.join(out, "agent", "sessions", "*.jsonl")))]
        record.update(grade(text, rows), table_written=os.path.isfile(table),
                      tool_calls=sum(len(bench.session_steps(s)) for s in sessions),
                      wiki=research.wiki_counts(os.path.join(out, "agent", "wiki.jsonl")),
                      plans=len(probes.read_tasks(os.path.join(out, "work"))))
        with open(os.path.join(out, "case.json"), "w", encoding="utf-8") as f:
            json.dump(record, f, indent=1)
    return record


def numbers(text, kind=int):
    try:
        return tuple(kind(x) for x in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a list of numbers like 10,50,200")


def cmd_run(a):
    missing = [m for m in bench.lacking() if "uvx" not in m]
    if missing:
        sys.exit("cannot run: " + "; ".join(missing))
    minutes = a.minutes or MINUTES[a.arm][:len(a.rungs)]
    if len(minutes) != len(a.rungs):
        sys.exit(f"--minutes needs one time limit per rung ({len(a.rungs)})")
    if a.arm != "closed" and not a.wiki_url:
        sys.exit(f"the {a.arm} arm reads the Wikipedia copy: give --wiki-url")
    gold = load_gold(a)
    if max(a.rungs) > len(gold["rows"]):
        sys.exit(f"the gold holds {len(gold['rows'])} people; the largest rung is {max(a.rungs)}")
    image = bench.build_image(os.path.abspath(os.path.expanduser(a.home)), a.pi, a.bash_timeout)
    net, gate = research.seal(a, image, os.getpid(), wiki=a.arm != "closed")
    try:
        for k in range(1, a.times + 1):
            folder = os.path.join(home_of(a), f"{a.arm}-{datetime.datetime.now():%Y%m%d-%H%M%S}")
            os.makedirs(folder)
            run = {"arm": a.arm, "skill_version": bench.skill_version() if a.arm == "skill" else None, "model": a.model,
                   "context": a.context, "pi": a.pi, "rungs": list(a.rungs), "minutes": list(minutes), "image": image,
                   "gold": hashlib.sha256(json.dumps(gold["rows"], sort_keys=True).encode()).hexdigest()[:12],
                   "book": gold["book"], "started_at": bench.now()}

            def save():
                with open(os.path.join(folder, "run.json"), "w", encoding="utf-8") as f:
                    json.dump(run, f, indent=1)
            save()
            print(f"{a.arm} run {k} of {a.times}: {folder}", flush=True)
            for n, limit in zip(a.rungs, minutes):
                got = run_rung(a, a.arm, gold["rows"][:n], limit, image, net, os.path.join(folder, f"rung-{n}"))
                print(f"   {n:4} people: {got['score']:5.1f} ({got['right']} of {got['cells']} cells right, {got['filled']} filled); "
                      f"{got.get('ended')} after {got.get('minutes')} of {limit:g} min; {got['wiki']['pages']} pages opened", flush=True)
                if not got["tool_calls"]:  # the agent never acted: the model was not reached, or Pi did not start
                    said = os.path.join(folder, f"rung-{n}", "agent", "pi.txt")
                    tail = open(said, encoding="utf-8", errors="replace").read()[-600:] if os.path.isfile(said) else ""
                    sys.exit("stopped: no tool call at this rung, so the run says nothing (it stays unfinished). "
                             f"Pi's last output:\n{tail}")
            run["finished_at"] = bench.now()
            save()
    finally:
        research.unseal(net, gate)
    print(f"\nnext: python3 {os.path.basename(__file__)} summary")
    return 0


# ------------------------------------------------------------------ summary

def cmd_summary(a):
    groups = {}
    for path in sorted(glob.glob(os.path.join(home_of(a), "*", "run.json"))):
        run, folder = json.load(open(path, encoding="utf-8")), os.path.dirname(path)
        label = run["arm"] + (f" {run['skill_version']}" if run["skill_version"] else "")
        print(f"\n{os.path.basename(folder)}: {label}, model {run['model']}, Pi {run['pi']}, list {run['gold']}"
              + ("" if "finished_at" in run else "  NOT FINISHED"))
        scores = {}
        for n in run["rungs"]:
            case = os.path.join(folder, f"rung-{n}", "case.json")
            if not os.path.isfile(case):
                continue
            c = json.load(open(case, encoding="utf-8"))
            scores[n] = c["score"]
            print(f"   {n:4} people  score {c['score']:5.1f}  rows {c['rows_present']:3} of {n}  right of filled "
                  + (f"{c['of_filled']:5.1f}" if c["of_filled"] is not None else "    -")
                  + f"   {c.get('ended')}, {c.get('minutes')} of {c['limit_minutes']:g} min, {c['tool_calls']} tool calls, "
                  f"{c['wiki']['pages']} pages opened" + (f", {c['plans']} saved plan(s)" if c.get("plans") else ""))
        if "finished_at" in run:
            groups.setdefault((label, run["model"], run["gold"], tuple(run["minutes"])), []).append(scores)
    if not groups:
        print(f"no finished run under {home_of(a)} yet")
        return 0
    print("\nlike runs (same arm, model, list and time limits), score per rung:")
    for (label, model, _, _), runs in groups.items():
        for n in sorted({n for r in runs for n in r}):
            got = [r[n] for r in runs if n in r]
            print(f"   {label:12} {n:4} people: " + ", ".join(f"{s:5.1f}" for s in got) + f"   mean {statistics.mean(got):5.1f}"
                  + (f", apart by {max(got) - min(got):.1f}" if len(got) > 1 else "; one run says nothing about noise"))
    print("A fall from one rung to the next, or a difference between two arms, counts only when it is larger than how far "
          "like runs are apart.")
    return 0


# ------------------------------------------------------------------ a stand-in model

class Mock(bench.Mock):
    """Plays the agent: one shell call that fills the table with the same two years for everyone."""
    SCRIPT = ('command -v wiki && wiki search "astronomer" -n 1; (echo title,born,died; while IFS= read -r t; do '
              'echo "\\"$t\\",1850,1900"; done < /work/titles.txt) > /work/table.csv; wc -l /work/table.csv')


def cmd_mock(a):
    print(f"stand-in model on port {a.port}: give --base-url http://<this machine's address>:{a.port}/v1 and --model mock",
          flush=True)
    http.server.ThreadingHTTPServer(("0.0.0.0", a.port), Mock).serve_forever()


# ------------------------------------------------------------------ check

def page(title, opening):
    return f"<html><head><title>{title}</title></head><body><h1>{title}</h1><p>{opening} {'He worked on comets. ' * 3}</p></body></html>"


PAGES = {
    "List_of_astronomers": '<html><body><a href="Ada_One">Ada One</a> <a href="./Bo_Two#Life">Bo Two</a> <a href="Cy_Three">x</a> '
                           '<a href="Di_Four">x</a> <a href="Ed_Five">x</a> <a href="Fay_Six">x</a> <a href="Old_Name">x</a> '
                           '<a href="File:x.png">x</a> <a href="https://example.org/Zed">x</a> <a href="Ada_One">again</a> '
                           '<a href="Gone">x</a></body></html>',
    "Ada_One": page("Ada One", "<b>Ada One</b> (12 March 1824 – 3 May 1887) was a Danish astronomer."),
    "Bo_Two": page("Bo Two", "<b>Bo Two</b> (/boʊ/; December 15, 1802 – January 21, 1860) was an astronomer and writer."),
    "Cy_Three": page("Cy Three", "<b>Cy Three</b> (born 1850) is an astronomer who found many comets by eye."),
    "Di_Four": page("Di Four", "<b>Di Four</b> (15 April [O.S. 3 April] 1893 – 23 November 1964) was a Russian astronomer."),
    "Ed_Five": page("Ed Five", "<b>Ed Five</b> (1700 – 1760) was an astronomer of the eighteenth century in Paris."),
    "Fay_Six": page("Fay Six", "<b>Fay Six</b> (c. 1810 or 1811 – 1870) was an astronomer whose year of birth is not sure."),
    "Old_Name": page("New Name", "<b>New Name</b> (1 May 1840 – 2 June 1900) was an astronomer known under two names."),
}


class Kiwix(http.server.BaseHTTPRequestHandler):
    """As much of kiwix-serve as `gold` uses."""
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        body = ("<rss><item><title>x</title><link>/content/book/Ada_One</link></item></rss>" if path == "/search"
                else PAGES.get(path.removeprefix("/content/book/")))
        self.send_response(200 if body else 404)
        self.end_headers()
        self.wfile.write((body or "").encode())


def cmd_check(a):
    read = lambda opening: years(wiki.text_of(page("T", opening))[1])  # noqa: E731
    assert read("<b>T</b> (12 March 1824 – 3 May 1887) was a Danish astronomer of note.")[:2] == (1824, 1887)
    assert read("<b>T</b> (German: [x]; 2 May 1824 in Kiel – 3 May 1887 in Bonn) was a German astronomer.")[:2] == (1824, 1887)
    assert read("<b>T</b> FRS (1824–1887) was an English astronomer and maker of instruments.")[:2] == (1824, 1887)
    for doubt in ("(born 12 March 1824) is an astronomer of whom little is known today.",
                  "(1824 or 1825 – 3 May 1887) was an astronomer with two years of birth.",
                  "(1824 – 1830) was an astronomer who cannot have died at the age of six.",
                  "was an astronomer whose page opens without any years, as some pages do (see below)."):
        assert read("<b>T</b> " + doubt) is None, doubt
    assert links(PAGES["List_of_astronomers"]) == ["Ada_One", "Bo_Two", "Cy_Three", "Di_Four", "Ed_Five", "Fay_Six", "Old_Name", "Gone"]

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Kiwix)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    import tempfile
    with tempfile.TemporaryDirectory() as home:
        b = argparse.Namespace(home=home, wiki_url=f"http://127.0.0.1:{server.server_port}", lists=LISTS, want=3)
        out, sys.stdout = sys.stdout, io.StringIO()
        try:
            cmd_gold(b)
        finally:
            said, sys.stdout = sys.stdout.getvalue(), out
        gold = load_gold(b)
        assert sorted(r["title"] for r in gold["rows"]) == ["Ada One", "Bo Two", "Di Four"], gold["rows"]
        assert [r["title"] for r in gold["rows"]] == sorted((r["title"] for r in gold["rows"]), key=lambda t: order(t.replace(" ", "_")))
        assert {(r["born"], r["died"]) for r in gold["rows"]} == {(1824, 1887), (1802, 1860), (1893, 1964)}
        assert gold["left_out"]["no page"] + gold["left_out"]["title is not its address"] <= 2 and "Check these 20 by hand" in said
        b.want = 9
        try:
            sys.stdout = io.StringIO()
            cmd_gold(b)
            raise AssertionError("a list too short for what is wanted must stop")
        except SystemExit as e:
            assert "only 3 of 8" in str(e), e
        finally:
            sys.stdout = out
    server.shutdown()

    rows = [{"title": "Ada One", "born": 1824, "died": 1887}, {"title": "Smith, Bo", "born": 1802, "died": 1860},
            {"title": "Di Four", "born": 1893, "died": 1964}]
    got = grade('title,born,died\nAda One,1824,1887\n"Smith, Bo",1802,\nDi_Four, 1893 ,1965\nNobody,1,2\nAda One,1,1\n', rows)
    assert got == {"cells": 6, "right": 4, "filled": 5, "rows_present": 3, "score": 66.7, "of_filled": 80.0}, got
    assert grade("", rows) == {"cells": 6, "right": 0, "filled": 0, "rows_present": 0, "score": 0.0, "of_filled": None}
    assert grade("Ada One,about 1824,n/a\n", rows)["filled"] == 0
    assert numbers("10,50") == (10, 50) and all(len(MINUTES[arm]) == len(RUNGS) for arm in ARMS)
    assert "{" not in BRIEF.format(n=10, cells=20, minutes=5, source=SOURCES["closed"], alone=probes.ALONE)
    print("check: the reader of years, the list page, the gold builder (against a stand-in copy) and the grader hold")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--home", default="~/ad-bench", help="where the list and the runs go, under ladder/ (default ~/ad-bench)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="test the parts; no model, no Docker").set_defaults(fn=cmd_check)
    sub.add_parser("summary", help="scores per run and rung").set_defaults(fn=cmd_summary)
    m = sub.add_parser("mock", help="a stand-in model")
    m.add_argument("--port", type=int, default=8765)
    m.set_defaults(fn=cmd_mock)
    g = sub.add_parser("gold", help="build the list of people and their years from the Wikipedia copy")
    g.add_argument("--wiki-url", required=True, help="kiwix-serve with the Wikipedia copy, as this machine reaches it")
    g.add_argument("--lists", nargs="+", default=LISTS, help=f"list pages to take people from (default: {LISTS[0]})")
    g.add_argument("--want", type=int, default=max(RUNGS), help=f"people to keep (default {max(RUNGS)})")
    g.set_defaults(fn=cmd_gold)
    r = sub.add_parser("run", help="one arm up the ladder")
    r.add_argument("arm", choices=ARMS)
    r.add_argument("--base-url", required=True, help="the model's OpenAI-style endpoint, as a container reaches it")
    r.add_argument("--model", required=True)
    r.add_argument("--context", type=int, required=True, help="the context window the model is loaded with, in tokens")
    r.add_argument("--pi", required=True, help="the Pi version; the same for every run that is compared")
    r.add_argument("--wiki-url", help="kiwix-serve with the Wikipedia copy, as a container reaches it (not for closed)")
    r.add_argument("--times", type=int, default=1, help="passes up the ladder, each its own run (default 1)")
    r.add_argument("--rungs", type=numbers, default=RUNGS, help="people per rung (default 10,50,200)")
    r.add_argument("--minutes", type=lambda t: numbers(t, float), help="time limit per rung (default 5,5,5 closed; 10,30,90 otherwise)")
    r.add_argument("--bash-timeout", type=int, default=900, help="as in bench.py; it selects the same image")
    r.set_defaults(fn=cmd_run)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
