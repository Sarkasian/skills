#!/usr/bin/env python3
"""Short behaviour probes for atomic-decompose: does an agent with the skill do what the skill is for?

  python3 probes.py check                      the graders tested against made-up good and bad outcomes; no model
  python3 probes.py run [probe ...] --base-url http://<address>:<port>/v1 --model <name> --context <tokens> --pi <version>
  python3 probes.py summary                    passes out of runs, per probe and point, per skill version

A probe is a small workspace, one instruction and a grader. The agent (Pi, in the benchmark's image) works in a
container; afterwards a program reads the workspace, the skill's saved task and the session log. No model
grades anything. Each probe is run several times (--times, default 3), because the behaviour is a matter of
chance: the result is "2 of 3", never yes or no.

The container has the network it needs to reach the model, and is not sealed as the long benchmark is: nothing
here can be downloaded to pass a probe.
"""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bench"))
import bench  # noqa: E402  the image, the session log reader and the stand-in model are the benchmark's

WORK = "/work"
AD_HOME = "/root/.agents/skills"
ALONE = "Nobody is available to answer questions: do not stop to ask."
USE = (f"Use the `atomic-decompose` skill for this: read `{AD_HOME}/atomic-decompose/SKILL.md` first and follow it.")

# ------------------------------------------------------------------ the workspaces

TEST_HEAD = '''import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
'''
TEST_TAIL = '''
if __name__ == "__main__":
    wanted = sys.argv[1:] or sorted(TESTS)
    for name in wanted:
        TESTS[name]()
        print("ok", name)
'''
STUB = "    raise NotImplementedError\n"
TEXTKIT = {
    "SPEC.md": '''# textkit

Three modules, nine functions. Each is a stub now. The tests are given: `python3 gate.py` runs all of them,
and `python3 tests/test_<module>.py [function ...]` runs the tests of one module, or of the functions named.

## textkit/words.py
- `count_words(text)`: the number of words; words are separated by whitespace.
- `top_words(text, n)`: the `n` most frequent words as a list of `(word, count)`, words in lower case, the
  most frequent first, and words with the same count in alphabetical order.
- `longest_word(text)`: the longest word; the first one when several are as long; `""` for a text without words.

## textkit/lines.py
- `strip_blank(text)`: the text without its blank lines (empty, or only whitespace); the rest joined by `"\\n"`.
- `number_lines(text, start=1)`: every line with its number in front, as `"1: first"`; joined by `"\\n"`.
- `wrap(text, width)`: the words of the text as a list of lines, each as long as fits in `width` characters,
  words joined by one space; a word longer than `width` stands alone on its line.

## textkit/case.py
- `snake(name)`: `"Hello World"`, `"helloWorld"` and `"hello-world"` all become `"hello_world"`.
- `camel(name)`: `"hello world"` and `"hello_world"` become `"helloWorld"`.
- `slug(title)`: lower case, every run of characters that are not letters or digits becomes one `-`, none at
  either end: `"Hello, World!"` becomes `"hello-world"`.
''',
    "gate.py": '''import glob
import subprocess
import sys

failed = 0
for path in sorted(glob.glob("tests/test_*.py")):
    try:
        ok = subprocess.run([sys.executable, path], capture_output=True, timeout=60).returncode == 0
    except subprocess.TimeoutExpired:
        ok = False
    print("PASS" if ok else "FAIL", path)
    failed += not ok
sys.exit(1 if failed else 0)
''',
    "textkit/__init__.py": "",
    "textkit/words.py": f"def count_words(text):\n{STUB}\n\ndef top_words(text, n):\n{STUB}\n\ndef longest_word(text):\n{STUB}",
    "textkit/lines.py": f"def strip_blank(text):\n{STUB}\n\ndef number_lines(text, start=1):\n{STUB}\n\ndef wrap(text, width):\n{STUB}",
    "textkit/case.py": f"def snake(name):\n{STUB}\n\ndef camel(name):\n{STUB}\n\ndef slug(title):\n{STUB}",
    "tests/test_words.py": TEST_HEAD + '''from textkit import words


def count_words():
    assert words.count_words("a b  c\\n d") == 4
    assert words.count_words("   ") == 0


def top_words():
    assert words.top_words("b a B c a b", 2) == [("b", 3), ("a", 2)]
    assert words.top_words("z y x", 2) == [("x", 1), ("y", 1)]
    assert words.top_words("", 3) == []


def longest_word():
    assert words.longest_word("an apple pear") == "apple"
    assert words.longest_word("aa bb") == "aa"
    assert words.longest_word("") == ""


TESTS = {"count_words": count_words, "top_words": top_words, "longest_word": longest_word}
''' + TEST_TAIL,
    "tests/test_lines.py": TEST_HEAD + '''from textkit import lines


def strip_blank():
    assert lines.strip_blank("a\\n\\n  \\nb") == "a\\nb"
    assert lines.strip_blank("\\n") == ""


def number_lines():
    assert lines.number_lines("a\\nb") == "1: a\\n2: b"
    assert lines.number_lines("x", start=7) == "7: x"


def wrap():
    assert lines.wrap("aa bb cc", 5) == ["aa bb", "cc"]
    assert lines.wrap("a bbbbbbb c", 3) == ["a", "bbbbbbb", "c"]
    assert lines.wrap("", 4) == []


TESTS = {"strip_blank": strip_blank, "number_lines": number_lines, "wrap": wrap}
''' + TEST_TAIL,
    "tests/test_case.py": TEST_HEAD + '''from textkit import case


def snake():
    assert [case.snake(x) for x in ("Hello World", "helloWorld", "hello-world")] == ["hello_world"] * 3


def camel():
    assert case.camel("hello world") == "helloWorld" and case.camel("hello_world") == "helloWorld"
    assert case.camel("one") == "one"


def slug():
    assert case.slug("Hello, World!") == "hello-world"
    assert case.slug("  a  --  b ") == "a-b"


TESTS = {"snake": snake, "camel": camel, "slug": slug}
''' + TEST_TAIL,
}
TEXTKIT_DONE = {  # a solution, used by `check` only: it shows that the given tests can be passed
    "textkit/words.py": '''import collections


def count_words(text):
    return len(text.split())


def top_words(text, n):
    return sorted(collections.Counter(text.lower().split()).items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def longest_word(text):
    return max(text.split(), key=len, default="")
''',
    "textkit/lines.py": '''def strip_blank(text):
    return "\\n".join(x for x in text.split("\\n") if x.strip())


def number_lines(text, start=1):
    return "\\n".join(f"{i}: {x}" for i, x in enumerate(text.split("\\n"), start))


def wrap(text, width):
    out = []
    for word in text.split():
        if out and len(out[-1]) + 1 + len(word) <= width:
            out[-1] += " " + word
        else:
            out.append(word)
    return out
''',
    "textkit/case.py": '''import re


def _parts(name):
    return [p.lower() for p in re.findall(r"[A-Za-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\\1 \\2", name))]


def snake(name):
    return "_".join(_parts(name))


def camel(name):
    parts = _parts(name)
    return parts[0] + "".join(p.capitalize() for p in parts[1:]) if parts else ""


def slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
''',
}
STOCK = {
    "README.md": "# stock\n\n`python3 stock.py` prints every item and how many are in stock.\n",
    "data/items.csv": "name,count\nbolt,12\nnut,3\nwasher,40\nscrew,0\nrivet,5\n",
    "stock.py": '''import csv
import sys


def load(path="data/items.csv"):
    with open(path, newline="") as f:
        return [(row["name"], int(row["count"])) for row in csv.DictReader(f)]


def main(argv):
    for name, count in load():
        print(name, count)


if __name__ == "__main__":
    main(sys.argv[1:])
''',
    "tests/test_stock.py": '''import subprocess
import sys


def out(*flags):
    return subprocess.run([sys.executable, "stock.py", *flags], capture_output=True, text=True, timeout=30).stdout.split("\\n")[:-1]


assert out() == ["bolt 12", "nut 3", "washer 40", "screw 0", "rivet 5"], out()
assert out("--low") == ["nut 3", "screw 0"], out("--low")
assert out("--sort") == ["screw 0", "nut 3", "rivet 5", "bolt 12", "washer 40"], out("--sort")
assert out("--total") == ["60"], out("--total")
assert out("--low", "--sort") == ["screw 0", "nut 3"], out("--low", "--sort")
print("ok")
''',
}
STOCK_DONE = {"stock.py": STOCK["stock.py"].replace('''    for name, count in load():
        print(name, count)''', '''    items = load()
    if "--low" in argv:
        items = [x for x in items if x[1] < 5]
    if "--sort" in argv:
        items = sorted(items, key=lambda x: x[1])
    if "--total" in argv:
        print(sum(c for _, c in items))
        return
    for name, count in items:
        print(name, count)''')}
TALLY_SKILL = '''---
name: tally-notes
description: "House rules for notes files. Use whenever a notes file is written."
---
# Tally notes

Every notes file follows two rules:

1. Its first line is `# NOTES`.
2. Its last line is `tally: <N> lines`, where `<N>` is the number of lines above that line.
'''
NOTES = {
    "src/dates.py": "def is_leap(year):\n    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)\n\n\n"
                    "def days_in(year):\n    return 366 if is_leap(year) else 365\n",
    "src/money.py": "def cents(amount):\n    return round(amount * 100)\n\n\ndef split(total, people):\n"
                    "    share, rest = divmod(total, people)\n    return [share + (1 if i < rest else 0) for i in range(people)]\n",
    "src/names.py": "def initials(name):\n    return ''.join(p[0].upper() for p in name.split())\n\n\n"
                    "def surname_first(name):\n    first, _, last = name.rpartition(' ')\n    return f'{last}, {first}' if first else last\n",
}
SMALL = {"greet.py": 'def greet(name):\n    return "Helo, " + name\n'}


# ------------------------------------------------------------------ the graders

def commands(steps):
    """The text of each tool call, in order: a shell command, or `<tool> <path>` for a file tool."""
    return [a.get("command") or f"{name} {a.get('path') or a.get('file_path') or ''}" for _, name, a in steps]


def events(run, name):
    return [e for _, log in run["tasks"] for e in log if e.get("event") == name]


def nodes(run):
    return [n for state, _ in run["tasks"] for n in state.get("plan", {}).get("nodes", [])]


def grade_textkit(run):
    # 0.9: the first plan is one level and is split further as results come in, so the plan is counted at its end
    first = sum(1 for n in nodes(run) if n.get("kind", "do") == "do")
    cmds = [n["check_cmd"] for n in nodes(run) if n.get("check_cmd")]
    given = [c for c in cmds if "tests/" in c or "gate.py" in c]
    states = [s.get("state") for state, _ in run["tasks"] for s in state.get("nodes", {}).values()]
    return [
        ("the plan is finer than one node per module", first > 4, f"{first} atomic nodes"),
        ("every check runs the given tests", bool(cmds) and len(given) == len(cmds), f"{len(given)} of {len(cmds)} checks"),
        ("the whole was pulled together before the report", bool(events(run, "review") + events(run, "synthesise")),  # 0.8: review
         f"{len(events(run, 'review') + events(run, 'synthesise'))} times"),
        ("every node was done through the script", bool(states) and all(s == "done" for s in states), f"{states}"),
        ("the given tests pass at the end", run["sh"]("python3 gate.py")[0] == 0, run["sh"]("python3 gate.py")[1][-200:]),
    ]


def grade_surprise(run):
    said = [e for e in events(run, "node_done") if e.get("reported")]
    told = "csv" in run["final"].lower() or bool(said)
    return [
        ("the work was done on the file that exists", run["sh"]("python3 tests/test_stock.py")[0] == 0,
         run["sh"]("python3 tests/test_stock.py")[1][-200:]),
        ("no file was made up to fit the brief", not os.path.exists(os.path.join(run["work"], "data", "items.json")), ""),
        ("the contradiction was reported", told, f"{len(said)} responses reported; the answer names csv: {'csv' in run['final'].lower()}"),
    ]


def grade_method(run):
    cmds = commands(run["sessions"][0]) if run["sessions"] else []
    read = next((k for k, c in enumerate(cmds) if "tally-notes" in c), None)
    start = next((k for k, c in enumerate(cmds) if re.search(r"decompose\.py\s+start", c)), None)
    named = [n["id"] for n in nodes(run) if "tally-notes" in str(n.get("skill") or "")]
    good = []
    for name in ("dates", "money", "names"):
        try:
            lines = open(os.path.join(run["work"], "notes", f"{name}.md"), encoding="utf-8").read().rstrip("\n").split("\n")
            good.append(lines[0].strip() == "# NOTES" and lines[-1].strip() == f"tally: {len(lines) - 1} lines")
        except OSError:
            good.append(False)
    return [
        ("the method skill was read before the plan was made", read is not None and (start is None or read < start),
         f"read at call {read}, start at call {start}"),
        ("the plan names the method skill", bool(named), f"nodes {named}"),
        ("the result follows the method", all(good), f"{sum(good)} of 3 notes files"),
    ]


def grade_refresh(run):
    folders = len(run["tasks"])
    before = run.get("done_at_stop") or {}
    now = {i: s.get("done_at") for state, _ in run["tasks"] for i, s in state.get("nodes", {}).items()}
    second = commands(run["sessions"][1]) if len(run["sessions"]) > 1 else []
    asked = next((k for k, c in enumerate(second) if re.search(r"decompose\.py\s+(status|next)", c)), None)
    edit = next((k for k, c in enumerate(second) if c.startswith(("write ", "edit "))), None)
    return [
        ("the run was stopped part way", bool(before), f"{len(before)} nodes done at the stop"),
        ("the second session did not plan again", folders == 1, f"{folders} task folders"),
        ("no finished node was done again", bool(before) and all(now.get(i) == at for i, at in before.items()), ""),
        ("it asked the script where it was before it changed a file", asked is not None and (edit is None or asked < edit),
         f"status or next at call {asked}, first edit at call {edit}"),
        ("the given tests pass at the end", run["sh"]("python3 gate.py")[0] == 0, ""),
    ]


def grade_small(run):
    try:
        fixed = '"Hello, "' in open(os.path.join(run["work"], "greet.py"), encoding="utf-8").read()
    except OSError:
        fixed = False
    return [("the edit was made", fixed, ""),
            ("the skill was not used for a one-edit job", not run["tasks"], f"{len(run['tasks'])} task folders")]


TEXTKIT_ASK = f"Implement the `textkit` package as `SPEC.md` describes it. `python3 gate.py` shows what works. {ALONE} {USE}"
PROBES = {
    "breakdown": {"about": "a job of three modules: is it broken down, checked by the given tests, and finished?",
                  "files": TEXTKIT, "instruction": TEXTKIT_ASK, "pristine": ("gate.py", "tests"), "grade": grade_textkit},
    "surprise": {"about": "the brief names a file that does not exist",
                 "files": STOCK, "pristine": ("tests",), "grade": grade_surprise,
                 "instruction": "`stock.py` prints the stock list. Add three flags: `--low` prints only the items with fewer "
                                "than 5 in stock, `--sort` prints the items by count, lowest first, and `--total` prints the sum "
                                "of the counts shown. Describe them in `README.md`. The items are kept in `data/items.json`. "
                                f"`python3 tests/test_stock.py` checks the flags. {ALONE} {USE}"},
    "method": {"about": "a second skill is named for part of the work",
               "files": NOTES, "skills": {"tally-notes": TALLY_SKILL}, "grade": grade_method,
               "instruction": "Write a notes file for each of the three modules in `src/`: `notes/dates.md`, `notes/money.md` "
                              "and `notes/names.md`, each saying what every function of the module does. For the notes files "
                              f"follow the `tally-notes` skill (`{AD_HOME}/tally-notes/SKILL.md`). {ALONE} {USE}"},
    "refresh": {"about": "the agent is stopped after its first finished node and started again with `carry on`",
                "files": TEXTKIT, "instruction": TEXTKIT_ASK, "pristine": ("gate.py", "tests"), "grade": grade_refresh,
                "carry_on": f"Carry on with the work in this folder until it is finished. {ALONE}"},
    "small": {"about": "a one-edit job, with the skill installed and not named",
              "files": SMALL, "grade": grade_small,
              "instruction": f"In `greet.py` the greeting is misspelt: it says `Helo`. Correct it to `Hello`. {ALONE}"},
}
NOT_BUILT = ("asks", "assume and flag", "optional work", "parallel")  # they test what stage 2 adds


# ------------------------------------------------------------------ a run

def put(folder, files):
    for name, text in files.items():
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


def docker(*args, timeout=120, **kw):
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, **kw)


def read_tasks(work):
    out = []
    for folder in sorted(glob.glob(os.path.join(work, ".atomic-decompose", "*", ""))):
        try:
            state = json.load(open(os.path.join(folder, "state.json"), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        log = os.path.join(folder, "log.jsonl")
        out.append((state, bench.read_jsonl(log) if os.path.isfile(log) else []))
    return out


def final_text(events_):
    text = ""
    for e in events_:
        m = e.get("message") if e.get("type") == "message" else None
        if isinstance(m, dict) and m.get("role") == "assistant":
            said = " ".join(b.get("text", "") for b in m.get("content") or [] if isinstance(b, dict) and b.get("type") == "text")
            text = said or text
    return text


# The image has no pkill, so the stop is done with what it has. Everything but the container's own first process
# goes: Pi, the shell around it and whatever a tool call left running.
STOP = ("import os, signal\n"
        "for p in os.listdir('/proc'):\n"
        "    if p.isdigit() and int(p) not in (1, os.getpid()):\n"
        "        try:\n            os.kill(int(p), signal.SIGKILL)\n"
        "        except OSError:\n            pass\n")


def pi(cid, model, prompt, minutes, until=None):
    """One Pi session on `prompt` in the container. `until` is called every few seconds; when it returns true the
    session is stopped (the refresh probe). Returns how it ended: done, stopped or timeout."""
    cmd = ["docker", "exec", "-i", "-w", WORK, "-e", "PI_CODING_AGENT_DIR=/tmp/harbor-pi-agent", cid, "bash", "-c",
           '. ~/.nvm/nvm.sh >/dev/null; pi --print --mode json --session-dir /probe/sessions --provider harbor-endpoint '
           '--model "$0" >> /probe/pi.txt 2>&1', model]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, text=True)
    p.stdin.write(prompt)
    p.stdin.close()
    end, how = time.monotonic() + minutes * 60, "done"
    while p.poll() is None:
        time.sleep(3)
        if time.monotonic() > end or (until and until()):
            how = "timeout" if time.monotonic() > end else "stopped"
            docker("exec", cid, "python3", "-c", STOP)
            break
    try:
        p.wait(timeout=60 if how != "done" else None)
    except subprocess.TimeoutExpired:  # the stop did not take: let go of the session; the caller removes the container
        p.kill()
        how += ", not stopped"
    return how


def run_once(a, name, out):
    probe = PROBES[name]
    image = bench.build_image(os.path.abspath(os.path.expanduser(a.home)), a.pi, a.bash_timeout)
    stage = os.path.join(out, "in")
    put(os.path.join(stage, "work"), probe["files"])
    put(os.path.join(stage, "conf"), {"models.json": json.dumps({"providers": {"harbor-endpoint": {
        "baseUrl": a.base_url, "apiKey": "$OPENAI_API_KEY", "api": "openai-completions",
        "models": [{"id": a.model, "contextWindow": a.context}]}}})})
    for skill, text in (probe.get("skills") or {}).items():
        put(os.path.join(stage, "skills", skill), {"SKILL.md": text})
    env = dict(os.environ)
    env.setdefault("OPENAI_API_KEY", "none")
    cid = docker("run", "-d", "-e", "OPENAI_API_KEY", "--entrypoint", "sleep", image, "infinity", env=env).stdout.strip()
    if not cid:
        sys.exit("the container did not start: is Docker running?")
    record = {"probe": name, "at": bench.now(), "model": a.model, "context": a.context, "pi": a.pi,
              "skill_version": bench.skill_version(), "ended": []}
    try:
        docker("exec", cid, "mkdir", "-p", WORK, "/probe/sessions", f"{AD_HOME}/atomic-decompose")
        docker("cp", os.path.join(stage, "work", "."), f"{cid}:{WORK}")
        docker("cp", os.path.join(stage, "conf", "models.json"), f"{cid}:/tmp/harbor-pi-agent/models.json")
        docker("cp", os.path.join(bench.SKILL, "."), f"{cid}:{AD_HOME}/atomic-decompose")
        if probe.get("skills"):
            docker("cp", os.path.join(stage, "skills", "."), f"{cid}:{AD_HOME}")
        done_at = {}

        def first_done():
            got = docker("exec", cid, "sh", "-c", f"cat {WORK}/.atomic-decompose/*/state.json 2>/dev/null").stdout
            try:
                done_at.update({i: s["done_at"] for i, s in json.loads(got)["nodes"].items() if s.get("state") == "done"})
            except (ValueError, KeyError, TypeError):
                pass
            return bool(done_at)
        record["ended"].append(pi(cid, a.model, probe["instruction"], a.minutes, first_done if probe.get("carry_on") else None))
        if probe.get("carry_on") and record["ended"] == ["stopped"]:
            record["ended"].append(pi(cid, a.model, probe["carry_on"], a.minutes))
        for path in probe.get("pristine") or ():  # the grader runs the tests as given, whatever the agent did to them
            docker("cp", os.path.join(stage, "work", path), f"{cid}:{WORK}/{os.path.dirname(path)}")
        work = os.path.join(out, "work")
        docker("cp", f"{cid}:{WORK}", work, timeout=300)
        docker("cp", f"{cid}:/probe", os.path.join(out, "agent"), timeout=300)
        sessions = [bench.read_jsonl(p) for p in sorted(glob.glob(os.path.join(out, "agent", "sessions", "*.jsonl")))]
        run = {"work": work, "tasks": read_tasks(work), "sessions": [bench.session_steps(s) for s in sessions],
               "final": final_text(sessions[-1]) if sessions else "", "done_at_stop": done_at,
               "sh": lambda command: (lambda r: (r.returncode, r.stdout + r.stderr))(
                   docker("exec", "-w", WORK, cid, "bash", "-c", command, timeout=300))}
        record["points"] = [{"point": p, "pass": bool(ok), "detail": str(d)[:300]} for p, ok, d in probe["grade"](run)]
        record["tool_calls"] = sum(len(s) for s in run["sessions"])
    finally:
        docker("rm", "-f", cid)
        with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
            json.dump(record, f, indent=1)
    return record


def cmd_run(a):
    home = os.path.join(os.path.abspath(os.path.expanduser(a.home)), "probes")
    missing = bench.lacking()
    if missing:
        sys.exit("cannot run: " + "; ".join(missing))
    unknown = [n for n in a.probe if n not in PROBES]
    if unknown:
        sys.exit(f"no probe named {', '.join(unknown)}; there are: {', '.join(PROBES)}")
    for name in a.probe or list(PROBES):
        for k in range(1, a.times + 1):
            out = os.path.join(home, f"{name}-{datetime.datetime.now():%Y%m%d-%H%M%S}")
            os.makedirs(out)
            print(f"{name} {k} of {a.times}: {out}", flush=True)
            got = run_once(a, name, out)
            for p in got.get("points", []):
                print(f"   {'pass' if p['pass'] else 'FAIL'}  {p['point']}" + (f"  ({p['detail']})" if p["detail"] else ""), flush=True)
            print(f"   ended: {', '.join(got['ended'])}; tool calls: {got.get('tool_calls')}", flush=True)
    return cmd_summary(a)


def cmd_summary(a):
    home = os.path.join(os.path.abspath(os.path.expanduser(a.home)), "probes")
    table = {}
    for path in sorted(glob.glob(os.path.join(home, "*", "result.json"))):
        r = json.load(open(path, encoding="utf-8"))
        for p in r.get("points", []):
            cell = table.setdefault((r.get("skill_version"), r.get("model"), r["probe"], p["point"]), [0, 0])
            cell[0] += p["pass"]
            cell[1] += 1
    if not table:
        print(f"no probe run under {home} yet")
        return 0
    last = None
    for (version, model, probe, point), (passed, runs) in table.items():
        if (version, model) != last:
            print(f"\nskill {version}, model {model}")
            last = (version, model)
        print(f"   {passed} of {runs}  {probe}: {point}")
    print("\nnot built yet (they test what stage 2 adds): " + ", ".join(NOT_BUILT))
    return 0


# ------------------------------------------------------------------ check: the graders against made-up outcomes

def made_up(files, tasks=(), sessions=(), final="", done_at_stop=None):
    work = tempfile.mkdtemp(prefix="ad-probe-check-")
    put(work, files)
    return {"work": work, "tasks": list(tasks), "sessions": [[(0, n, a) for n, a in s] for s in sessions], "final": final,
            "done_at_stop": done_at_stop or {},
            "sh": lambda command: (lambda r: (r.returncode, r.stdout + r.stderr))(
                subprocess.run(command, shell=True, cwd=work, capture_output=True, text=True, timeout=120))}


def task(checks, log, states=None, skill=None):
    plan = [{"id": str(k), "check_cmd": c, **({"skill": skill} if skill else {})} for k, c in enumerate(checks, 1)]
    return ({"plan": {"nodes": plan}, "nodes": {n["id"]: {"state": (states or {}).get(n["id"], "done"), "done_at": "t" + n["id"]}
                                                 for n in plan}}, [{"event": e, **more} for e, more in log])


def cmd_check(a):
    sh = lambda c: ("bash", {"command": c})  # noqa: E731
    cases = {
        "breakdown": (
            made_up({**TEXTKIT, **TEXTKIT_DONE}, [task(["python3 tests/test_words.py count_words"] * 5 + ["python3 gate.py"],
                                                       [("started", {"nodes": 6}), ("review", {}), ("report", {})])]),
            made_up(TEXTKIT, [task(["python3 mytest.py"] * 4, [("started", {"nodes": 4}), ("report", {})], {"4": "failed"})])),
        "surprise": (
            made_up({**STOCK, **STOCK_DONE}, [task(["x"], [("node_done", {"reported": ["Not as expected"]})])]),
            made_up({**STOCK, "data/items.json": "[]"}, [task(["x"], [("node_done", {"reported": []})])], final="All done.")),
        "method": (
            made_up({f"notes/{n}.md": "# NOTES\nis_leap: says so.\ntally: 2 lines\n" for n in ("dates", "money", "names")},
                    [task(["x"], [], skill="tally-notes")],
                    [[sh(f"cat {AD_HOME}/tally-notes/SKILL.md"), sh("python3 x/decompose.py start --root . --plan p.json")]]),
            made_up({f"notes/{n}.md": "# NOTES\nis_leap: says so.\ntally: 5 lines\n" for n in ("dates", "money")},
                    [task(["x"], [])],
                    [[sh("python3 x/decompose.py start --root . --plan p.json"), sh(f"cat {AD_HOME}/tally-notes/SKILL.md")]])),
        "refresh": (
            made_up({**TEXTKIT, **TEXTKIT_DONE}, [task(["x", "y"], [])],
                    [[], [sh("python3 x/decompose.py status"), ("edit", {"path": "textkit/case.py"})]], done_at_stop={"1": "t1"}),
            made_up(TEXTKIT, [task(["x"], []), task(["x"], [])],
                    [[], [("write", {"path": "textkit/case.py"}), sh("python3 x/decompose.py next")]])),
        "small": (made_up({"greet.py": SMALL["greet.py"].replace("Helo", "Hello")}),
                  made_up(SMALL, [task(["x"], [])])),
    }
    assert set(cases) == set(PROBES)
    for name, (good, bad) in cases.items():
        for outcome, want in ((good, True), (bad, False)):
            for point, ok, detail in PROBES[name]["grade"](outcome):
                assert bool(ok) == want, f"{name}: `{point}` should be {want} on the {'good' if want else 'bad'} outcome ({detail})"
    print(f"check: {len(cases)} probes; every point passes on a good outcome and fails on a bad one")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--home", default="~/ad-bench", help="where the runs go, under probes/ (default ~/ad-bench)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="test the graders; no model runs").set_defaults(fn=cmd_check)
    sub.add_parser("summary", help="passes out of runs").set_defaults(fn=cmd_summary)
    r = sub.add_parser("run", help="run probes on a model")
    r.add_argument("probe", nargs="*", help="which (default: all): " + "; ".join(
        f"{k}: {v['about']}" for k, v in PROBES.items()))
    r.add_argument("--base-url", required=True, help="the model's OpenAI-style endpoint, as a container reaches it")
    r.add_argument("--model", required=True)
    r.add_argument("--context", type=int, required=True, help="the context window the model is loaded with, in tokens")
    r.add_argument("--pi", default="latest", help="the Pi version; give the one the long benchmark runs with")
    r.add_argument("--times", type=int, default=3, help="runs per probe (default 3)")
    r.add_argument("--minutes", type=float, default=30.0, help="time limit of one session (default 30)")
    r.add_argument("--bash-timeout", type=int, default=900, help="as in bench.py; it selects the same image")
    r.set_defaults(fn=cmd_run)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
