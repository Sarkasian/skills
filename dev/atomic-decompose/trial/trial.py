#!/usr/bin/env python3
"""Trial runner for the atomic-decompose tests (TDD C-7, API-12).

  trial.py freeze --small MIN MAX --medium MIN MAX --large MIN MAX      fix the judged set (DM-11)
  trial.py prepare --pair pi|cursor --task <id> --arm system|bare --n 1|2 --out <dir> ...
  trial.py collect --pair cursor --task <id> --arm system|bare --n 1|2 --out <dir> [--left-out "<reason>"] [--cut-off]
  trial.py run --pair pi --task <id> --arm system|bare --n 1|2 --out <dir> --base-url <url> --model <id> \\
      --wiki-url <url> --image <name> --subagents <n> [--one-pass <value>]     prepare, start, wait, collect (Pi)
  trial.py cut --pair pi --task <id> --arm system|bare --n 1|2 --out <dir>    have the waiting `run` end the container
  trial.py interrupt --pair pi|cursor --task <id> --out <dir> [--attempt <k>] ...   the interruption test (FR-14)

Every command takes --dry-run: it prints what it would write and writes nothing. A refusal is printed as
`ERROR [code] what is wrong and what to do` on stderr and exits 2, with nothing changed. Standard library only;
runs on Python 3.9 and on Windows and macOS. The functions take explicit folders so the self-test can call them on
made-up ones; the command line fills in the repository's defaults. The container engine is one injectable function
(`docker=`), so the self-test drives `run` with a fake and never needs Docker.
"""
import argparse
import datetime
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
TASKS = os.path.join(REPO, "dev", "atomic-decompose", "tasks")
SKILL = os.path.join(REPO, "skills", "atomic-decompose")
OBSERVER = os.path.join(HERE, "observe.py")
WIKI = os.path.join(HERE, "wiki.py")
LOCK = "judged.lock.json"
PAIRS = ("pi", "cursor")
ARMS = ("system", "bare")
SIZES = ("small", "medium", "large")
KINDS = ("code", "research")
ONE_PASS = ("direct", "size", "always")
MAX_SUBAGENTS = 32  # the most Pi Web takes (lib/subagent-settings.ts)
# DD-15: whether the token fields of Cursor's `stop` event count sub-agents' tokens. The owner writes the outcome of
# the hand check (TDD §8, FR-8) here; None until then.
CURSOR_STOP_COUNTS_SUBAGENTS = None
# The user's own copies of the skill. A run of either arm is refused while one exists (DD-13).
INSTALLED = (".agents/skills/atomic-decompose", ".cursor/skills/atomic-decompose",
             ".claude/skills/atomic-decompose", ".pi/agent/skills/atomic-decompose")
OURS = re.compile(r'decompose\.py"?\s+hook\b|observe\.py')  # a hooks.json entry written by `install cursor` or by prepare
OBSERVED = ("sessionStart", "stop", "preCompact", "subagentStart")
# The Pi pair's container (TDD §5, flow "Run and score the tests", step 3). The workspace and the trial's agent folder
# are mounted at these paths; the Pi hook written by `install pi` inside the container carries them (API-7).
WORK, AGENT = "/work", "/agent"
API = "http://127.0.0.1:30141"  # Pi Web inside the container; a sealed network publishes no port (API-11)
HARNESS = "pi-web"
NOT_INTERRUPTED = "not interrupted: the run settled first"  # DM-12
# The gate's forwarder (DD-18, written from research.py). Each argument is `<listen>=<host>:<port>[,http]`; `,http`
# rewrites the Host header to the upstream's own address, since some model servers answer 403 to a request that names
# another host, as a guard against DNS rebinding.
FORWARD = r"""import socket, sys, threading
def pipe(a, b):
    try:
        while True:
            data = a.recv(65536)
            if not data:
                break
            b.sendall(data)
    except OSError:
        pass
    for s in (a, b):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
def link(c, host, port, http):
    try:
        u = socket.create_connection((host, port), timeout=30)
        u.settimeout(None)
        if http:  # the request names the upstream as its host, and the connection carries this one request
            head = b""
            while b"\r\n\r\n" not in head and len(head) < 65536:
                data = c.recv(65536)
                if not data:
                    break
                head += data
            top, sep, rest = head.partition(b"\r\n\r\n")
            lines = [x for x in top.split(b"\r\n") if not x.lower().startswith((b"host:", b"connection:"))]
            lines[1:1] = [("Host: %s:%d" % (host, port)).encode(), b"Connection: close"]
            u.sendall(b"\r\n".join(lines) + sep + rest)
    except OSError:
        return c.close()
    t = threading.Thread(target=pipe, args=(c, u), daemon=True)
    t.start(); pipe(u, c); t.join(); c.close(); u.close()
def serve(listen, host, port, http):
    s = socket.create_server(("0.0.0.0", listen))
    while True:
        threading.Thread(target=link, args=(s.accept()[0], host, port, http), daemon=True).start()
for spec in sys.argv[1:]:
    listen, to = spec.split("=")
    host, port = to.removesuffix(",http").rsplit(":", 1)
    threading.Thread(target=serve, args=(int(listen), host, int(port), to.endswith(",http"))).start()
"""
# Run in a throwaway container on the sealed network with the path of the model's endpoint as its argument: one line
# each for the model, the Wikipedia copy and whether there is a way out.
PROBE = ("import socket, sys, urllib.error, urllib.request as u\n"
         "def ask(url):\n"
         "    try:\n        u.urlopen(url, timeout=20).read(1); return 'answers'\n"
         "    except urllib.error.HTTPError as e:\n"  # 401 or 404 still shows that the server answers
         "        return 'refuses the request (403)' if e.code == 403 else 'answers'\n"
         "    except Exception as e:\n        return 'fails: %s' % e\n"
         "print('model', ask('http://gate:8001' + sys.argv[1] + '/models'))\n"
         "print('wiki', ask('http://gate:8002/'))\n"
         "try:\n    socket.create_connection(('1.1.1.1', 443), 5); print('sealed no')\n"
         "except OSError:\n    print('sealed yes')\n")
# One request to Pi Web from inside the container: `python3 -c HTTP <method> <path> <timeout>`, a POST body on standard
# input; prints the status, then the body.
HTTP = ("import sys, urllib.request as u, urllib.error as e\n"
        "body = sys.stdin.buffer.read() if sys.argv[1] == 'POST' else None\n"
        "r = u.Request('" + API + "' + sys.argv[2], data=body, method=sys.argv[1], headers={'Content-Type': 'application/json'})\n"
        "try:\n    a = u.urlopen(r, timeout=float(sys.argv[3]))\nexcept e.HTTPError as x:\n    a = x\n"
        "print(a.getcode()); sys.stdout.write(a.read().decode('utf-8', 'replace'))\n")
# The event stream (API-11), one `data:` payload a line. Pi Web sends a heartbeat every 30 seconds, so a read that
# waits 120 is a dead stream.
STREAM = ("import sys, urllib.request as u\n"
          "with u.urlopen('" + API + "' + sys.argv[1], timeout=120) as r:\n"
          "    for line in r:\n"
          "        if line.startswith(b'data: '):\n"
          "            print(line[6:].decode('utf-8', 'replace').rstrip()); sys.stdout.flush()\n")


class Refusal(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


# ------------------------------------------------------------------ files and time

def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_json(path, code):
    try:
        data = json.loads(read(path))
    except (OSError, ValueError) as e:
        raise Refusal(code, f"{path} cannot be read as JSON: {e}")
    if not isinstance(data, dict):
        raise Refusal(code, f"{path} does not hold a JSON object")
    return data


def dump(obj):
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_time(text):
    """A datetime from an ISO 8601 string as `now()` and observe.py write it, or None."""
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def files_under(folder):
    """Relative paths of every file under the folder, `/`-separated, sorted; the same on every OS."""
    out = []
    for folder_path, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for name in files:
            out.append(os.path.relpath(os.path.join(folder_path, name), folder).replace(os.sep, "/"))
    return sorted(out)


def folder_hash(folder):
    """SHA-256 of a task folder's files (DM-11): each path, its size and its bytes as they are."""
    h = hashlib.sha256()
    for rel in files_under(folder):
        path = os.path.join(folder, rel)
        h.update(f"{rel}\0{os.path.getsize(path)}\0".encode("utf-8"))
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 16), b""):
                h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------ test tasks (DM-10)

def parts_fault(p):
    """What is wrong with a parsed parts.json, or None."""
    if not isinstance(p, dict):
        return "the top level is not an object"
    if p.get("kind") not in KINDS:
        return '`kind` must be "code" or "research"'
    if p.get("size") not in SIZES:
        return '`size` must be "small", "medium" or "large"'
    parts = p.get("parts")
    if not isinstance(parts, list) or not parts:
        return "`parts` must be a list with at least one part"
    if p["kind"] == "research":
        source = p.get("source")
        if not isinstance(source, dict) or not all(isinstance(source.get(k), str) and source[k].strip() for k in PAIRS):
            return "a research task needs `source`: one line of text under `pi` and one under `cursor`"
    seen = set()
    for i, part in enumerate(parts):
        where = f"parts[{i}]"
        if not isinstance(part, dict):
            return f"{where} is not an object"
        pid = part.get("id")
        if not isinstance(pid, str) or not pid or " " in pid:
            return f"{where}: `id` must be a string without spaces"
        if pid in seen:
            return f"{where}: the id {pid!r} is used twice"
        seen.add(pid)
        where = f"part {pid!r}"
        if not isinstance(part.get("title"), str) or not part["title"].strip():
            return f"{where}: `title` is missing"
        if p["kind"] == "research":
            facts = part.get("facts")
            if not isinstance(facts, list) or not facts or not all(isinstance(f, str) and f.strip() for f in facts):
                return f"{where}: `facts` must be a list of at least one string"
        else:
            tests = part.get("tests")
            if not isinstance(tests, dict):
                return f"{where}: `tests` must be an object with `needs`, `smoke` and `cmd`"
            needs = tests.get("needs")
            if not isinstance(needs, list) or not all(isinstance(n, str) and n for n in needs):
                return f"{where}: `tests.needs` must be a list of paths in the workspace"
            for key in ("smoke", "cmd"):
                if not isinstance(tests.get(key), str) or not tests[key].strip():
                    return f"{where}: `tests.{key}` must be a command"
    return None


def load_task(folder):
    """A test task (DM-10) as {"id", "set", "folder", "text", "parts"}; a Refusal names the file at fault."""
    folder = os.path.normpath(folder)
    if not os.path.isdir(folder):
        raise Refusal("task", f"there is no task folder at {folder}")
    md = os.path.join(folder, "task.md")
    if not os.path.isfile(md):
        raise Refusal("task-md", f"{md} is missing: the task text, the same for both arms and both pairs")
    text = read(md)
    if not text.strip():
        raise Refusal("task-md", f"{md} is empty")
    workspace = os.path.join(folder, "workspace")
    if not os.path.isdir(workspace):
        raise Refusal("workspace", f"{workspace} is missing: the folder of starting files (it may be empty)")
    parts_path = os.path.join(folder, "parts.json")
    if not os.path.isfile(parts_path):
        raise Refusal("parts-json", f"{parts_path} is missing: the kind, size and listed parts of the task")
    try:
        parts = json.loads(read(parts_path))
    except ValueError as e:
        raise Refusal("parts-json", f"{parts_path} is not valid JSON: {e}")
    fault = parts_fault(parts)
    if fault:
        raise Refusal("parts-json", f"{parts_path}: {fault}")
    # ponytail: `hidden/` is asked of code tasks only; a research task is scored against the `facts` of its parts and
    # has no tests to hide. Should research tasks get hidden material, require it here for both kinds.
    if parts["kind"] == "code" and not os.path.isdir(os.path.join(folder, "hidden")):
        raise Refusal("hidden", f"{os.path.join(folder, 'hidden')} is missing: the tests of the listed parts")
    return {"id": os.path.basename(folder), "set": os.path.basename(os.path.dirname(folder)), "folder": folder,
            "text": text, "parts": parts}


def find_task(tasks_dir, task_id):
    sets = [s for s in ("judged", "tuning") if os.path.isdir(os.path.join(tasks_dir, s, task_id))]
    if not sets:
        raise Refusal("task", f"no task {task_id!r} under {os.path.join(tasks_dir, 'judged')} or {os.path.join(tasks_dir, 'tuning')}")
    if len(sets) == 2:
        raise Refusal("task", f"task {task_id!r} is in both the judged and the tuning set; move one away")
    return load_task(os.path.join(tasks_dir, sets[0], task_id))


def list_tasks(tasks_dir, which):
    folder = os.path.join(tasks_dir, which)
    if not os.path.isdir(folder):
        return []
    return [os.path.join(folder, name) for name in sorted(os.listdir(folder))
            if not name.startswith(".") and os.path.isdir(os.path.join(folder, name))]


def prompt_text(task, pair):
    """The one text sent in a run: task.md and, for a research task, the pair's source line (DM-10)."""
    text = task["text"].rstrip("\n") + "\n"
    if task["parts"]["kind"] == "research":
        text += "\n" + task["parts"]["source"][pair].strip() + "\n"
    return text


# ------------------------------------------------------------------ freeze (DM-11)

def check_bounds(bounds):
    if not isinstance(bounds, dict) or set(bounds) != set(SIZES):
        raise Refusal("usage", "give the size bounds in listed parts: --small MIN MAX --medium MIN MAX --large MIN MAX")
    for size in SIZES:
        pair = bounds[size]
        if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(v, int) and v >= 1 for v in pair) and pair[0] <= pair[1]):
            raise Refusal("usage", f"the {size} bounds must be two whole numbers, MIN then MAX, from 1 up")


def freeze(tasks_dir, bounds=None, replace=None, why=None, today=None, dry_run=False, out=print):
    """Write judged.lock.json (DM-11) from the judged set. With the record in place, only `replace` (old id, new id)
    with a reason changes it: the other judged tasks must still match. Returns the record."""
    judged = os.path.join(tasks_dir, "judged")
    if not os.path.isdir(judged):
        raise Refusal("tasks", f"there is no judged set at {judged}")
    lock_path = os.path.join(tasks_dir, LOCK)
    old = read_json(lock_path, "lock") if os.path.exists(lock_path) else None
    if old and not replace:
        raise Refusal("frozen", f"{lock_path} exists: the judged set is frozen (FR-7). To replace one task, run "
                               f'freeze --replace <old id> <new id> --why "<reason>"')
    if replace and not old:
        raise Refusal("frozen", f"--replace needs the record {lock_path}, and there is none: run freeze without it")
    if replace and not (why and why.strip()):
        raise Refusal("usage", "--replace needs --why with the reason the task is replaced")
    bounds = bounds if bounds is not None else (old or {}).get("bounds")
    check_bounds(bounds)
    tasks = {}
    for folder in list_tasks(tasks_dir, "judged"):
        task = load_task(folder)
        size, count = task["parts"]["size"], len(task["parts"]["parts"])
        low, high = bounds[size]
        if not low <= count <= high:
            raise Refusal("bounds", f"{task['id']} lists {count} parts, outside the {size} bounds {low}-{high}")
        tasks[task["id"]] = folder_hash(folder)
    if not tasks:
        raise Refusal("tasks", f"{judged} holds no task")
    today = today or datetime.date.today().isoformat()
    replaced = list((old or {}).get("replaced", []))
    if replace:
        gone, new = replace
        if gone not in old.get("tasks", {}):
            raise Refusal("replace", f"{gone!r} is not a task of the record")
        if gone in tasks:
            raise Refusal("replace", f"{gone!r} is still under {judged}: move it away first")
        if new not in tasks:
            raise Refusal("replace", f"the new task {new!r} is not under {judged}")
        expected = (set(old["tasks"]) - {gone}) | {new}
        if set(tasks) != expected:
            raise Refusal("changed", f"the judged set differs from the record beyond the replacement: "
                                     f"{sorted(set(tasks) ^ expected)}")
        for tid, digest in old["tasks"].items():
            if tid != gone and tasks[tid] != digest:
                raise Refusal("changed", f"judged task {tid} no longer matches the record (FR-7): put it back, or replace it")
        replaced.append({"task": gone, "by": new, "date": today, "reason": why.strip()})
    lock = {"frozen": old["frozen"] if old else today, "bounds": bounds, "tasks": tasks, "replaced": replaced}
    out(f"{'would write' if dry_run else 'wrote'} {lock_path}")
    if dry_run:
        out(dump(lock).rstrip("\n"))
    else:
        write(lock_path, dump(lock))
    return lock


def check_judged(tasks_dir, task, arm):
    """DM-11: a judged task must match the record, and the system arm needs the record to exist."""
    if task["set"] != "judged":
        return
    lock_path = os.path.join(tasks_dir, LOCK)
    if not os.path.exists(lock_path):
        if arm == "system":
            raise Refusal("not-frozen", f"{task['id']} is a judged task and {lock_path} does not exist: run `freeze` "
                                        f"before a run with the system (FR-7); a bare run may go ahead")
        return
    lock = read_json(lock_path, "lock")
    digest = (lock.get("tasks") or {}).get(task["id"])
    if digest is None:
        raise Refusal("not-frozen", f"{task['id']} is not in {lock_path}: a judged task joins the set only through "
                                    f"`freeze --replace`")
    if folder_hash(task["folder"]) != digest:
        raise Refusal("changed", f"judged task {task['id']} no longer matches {lock_path} (FR-7): put it back, or "
                                 f"replace it with `freeze --replace`")


# ------------------------------------------------------------------ prepare (API-12)

def check_home(home):
    """DD-13: refuse while the user's own folders hold the skill or our hook entries, in either arm."""
    for rel in INSTALLED:
        path = os.path.join(home, *rel.split("/"))
        if os.path.lexists(path):
            raise Refusal("installed", f"a copy of the skill is installed for the user at {path}: move it away before a "
                                       f"trial of either arm; the trial gets its own copy (DD-13)")
    hooks = os.path.join(home, ".cursor", "hooks.json")
    if not os.path.isfile(hooks):
        return
    try:
        data = json.loads(read(hooks))
    except (OSError, ValueError):
        return  # not JSON: Cursor loads no hook from it, so none of ours runs
    entries = data.get("hooks") if isinstance(data, dict) else None
    for event, items in (entries.items() if isinstance(entries, dict) else ()):
        for item in (items if isinstance(items, list) else ()):
            command = item.get("command", "") if isinstance(item, dict) else ""
            if isinstance(command, str) and OURS.search(command):
                raise Refusal("installed", f"{hooks} holds our entry under {event!r} ({command}): run "
                                           f"`decompose.py install cursor --remove` (or take it out) before a trial")


def trial_folder(out, pair, task_id, arm, n, attempt):
    return os.path.join(out, pair, task_id, f"{arm}-{n}-{attempt}")


def observer_entries(hooks, python, observer, log):
    """Add the observer under each of OBSERVED to a parsed hooks.json, keeping every other entry."""
    hooks.setdefault("version", 1)
    table = hooks.setdefault("hooks", {})
    for event in OBSERVED:
        table.setdefault(event, []).append({"command": f'"{python}" "{observer}" "{log}"', "timeout": 10})
    return hooks


def copy_skill(skill_dir, target):
    shutil.copytree(skill_dir, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))


def prepare(pair, task_id, arm, n, out, attempt=1, one_pass=None, subagents=None, base_url=None, model=None,
            tasks_dir=TASKS, skill_dir=SKILL, home=None, python=None, observer=OBSERVER, dry_run=False, say=print, name=None):
    """Make <trial> for one arm (TDD §5, flow "Run and score the tests", step 2). Returns the trial folder.
    `name` replaces the folder's `<arm>-<n>-<attempt>` (the interruption test's `interrupt-<attempt>`)."""
    home = home or os.path.expanduser("~")
    python = python or sys.executable
    if pair not in PAIRS or arm not in ARMS or n not in (1, 2) or not (isinstance(attempt, int) and attempt >= 1):
        raise Refusal("usage", "--pair pi|cursor, --arm system|bare, --n 1|2 and --attempt from 1 up")
    if one_pass is not None and one_pass not in ONE_PASS:
        raise Refusal("usage", "--one-pass takes direct, size or always")
    if arm == "bare" and one_pass is not None:
        raise Refusal("usage", "the bare arm has no --one-pass: it runs without the system")
    if subagents is not None and not (isinstance(subagents, int) and 0 <= subagents <= MAX_SUBAGENTS):
        raise Refusal("usage", f"--subagents takes a number from 0 to {MAX_SUBAGENTS}, the most Pi Web takes")
    if pair == "pi":
        if subagents is None:
            raise Refusal("usage", "a Pi prepare needs --subagents in both arms, so that both have the sub-agent tool "
                                   "or lack it together (DD-29)")
        if not base_url or not model:
            raise Refusal("usage", "a Pi prepare needs --base-url and --model: the one provider and model of the trial's "
                                   "models.json")
    elif arm == "bare" and subagents is not None:
        raise Refusal("usage", "in the Cursor pair --subagents belongs to the system arm alone: the bare agent's Task "
                               "tool is there whatever it says (DD-29)")
    task = find_task(tasks_dir, task_id)
    check_judged(tasks_dir, task, arm)
    check_home(home)
    trial = os.path.join(out, pair, task_id, name) if name else trial_folder(out, pair, task_id, arm, n, attempt)
    if os.path.exists(trial):
        raise Refusal("exists", f"{trial} exists: give the next --attempt, or move it away")
    engine = os.path.join(skill_dir, "scripts", "decompose.py")
    if arm == "system" and not os.path.isfile(engine):
        raise Refusal("skill", f"no engine at {engine}: the system arm copies the skill folder {skill_dir}")
    workspace = os.path.join(trial, "workspace")
    agent_dir = os.path.join(trial, "agent") if pair == "pi" else None
    prompt = prompt_text(task, pair)
    record = {"pair": pair, "task": task_id, "set": task["set"], "arm": arm, "n": n, "attempt": attempt,
              "settings": {"one_pass": one_pass if arm == "system" else None, "subagents": subagents},
              "skill_source": skill_dir if arm == "system" else None, "agent_dir": agent_dir, "prompt": prompt,
              # read now, when the copy is made: the repository may move before `collect` (DM-12 `commit`)
              "commit": skill_commit(skill_dir) if arm == "system" else None, "engine_version": engine_version(skill_dir),
              "prepared": now()}
    verb = "would write" if dry_run else "wrote"

    def put(path, text):
        say(f"{verb} {path}")
        if not dry_run:
            write(path, text)

    try:
        say(f"{'would copy' if dry_run else 'copied'} {os.path.join(task['folder'], 'workspace')} to {workspace}")
        if not dry_run:
            shutil.copytree(os.path.join(task["folder"], "workspace"), workspace)
        if arm == "system":
            store = os.path.join(workspace, ".atomic-decompose")
            config = {"no_user": True}
            if one_pass is not None:
                config["one_pass"] = one_pass
            if subagents is not None:
                config["subagents"] = subagents
            put(os.path.join(store, ".gitignore"), "*\n")
            put(os.path.join(store, "config.json"), dump(config))
        if pair == "cursor":
            hooks_path = os.path.join(workspace, ".cursor", "hooks.json")
            hooks = read_json(hooks_path, "hooks-json") if os.path.isfile(hooks_path) else {}
            put(hooks_path, dump(observer_entries(hooks, python, observer, os.path.join(trial, "observe.jsonl"))))
            if arm == "system":
                copy = os.path.join(workspace, ".cursor", "skills", "atomic-decompose")
                say(f"{'would copy' if dry_run else 'copied'} {skill_dir} to {copy}")
                command = [python, os.path.join(copy, "scripts", "decompose.py"), "install", "cursor", "--project", workspace]
                say(f"{'would run' if dry_run else 'ran'} {' '.join(command[2:])} with the copied engine")
                if not dry_run:
                    copy_skill(skill_dir, copy)
                    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
                    if done.returncode != 0:
                        raise Refusal("install", f"the copied engine's `install cursor --project` failed "
                                                 f"(exit {done.returncode}): {done.stderr.strip() or done.stdout.strip()}")
        else:
            settings = {"builtInEnabled": subagents > 0}
            if subagents > 0:
                settings["maxConcurrent"] = subagents
            put(os.path.join(agent_dir, "agents", "settings.json"), dump(settings))
            models = {"providers": {"trial": {"baseUrl": base_url, "api": "openai-completions",
                                              "apiKey": "$OPENAI_API_KEY", "models": [{"id": model}]}}}
            put(os.path.join(agent_dir, "models.json"), dump(models))
            if arm == "system":
                copy = os.path.join(agent_dir, "skills", "atomic-decompose")
                say(f"{'would copy' if dry_run else 'copied'} {skill_dir} to {copy}")
                if not dry_run:
                    copy_skill(skill_dir, copy)
        put(os.path.join(trial, "prepare.json"), dump(record))
    except BaseException:
        if not dry_run and os.path.isdir(trial):
            shutil.rmtree(trial, ignore_errors=True)  # only the folder this call made: it did not exist above
        raise
    say(f"Trial: {trial}")
    if pair == "cursor":
        say(f"Open this folder in Cursor: {workspace}")
        say("Start a new chat with the pair's model, paste the text below, and send nothing else. "
            "When the chat rests, run `collect` with the same options.")
    else:
        say(f"Pi agent folder: {agent_dir}")
    say("Prompt:\n---\n" + prompt.rstrip("\n"))
    return trial


# ------------------------------------------------------------------ collect (DM-12, Cursor)

def read_observations(path):
    """The lines of observe.jsonl (DM-14) that parse; a torn line is skipped."""
    if not os.path.isfile(path):
        return []
    events = []
    for line in read(path).splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            events.append(event)
    return events


def measure(events):
    """What DM-12 takes from DM-14 for a Cursor run (TDD §5, flow "Run and score the tests", step 5; DD-15)."""
    starts = [parse_time(e.get("at")) for e in events if e.get("event") == "start"]
    stops = [e for e in events if e.get("event") == "stop"]
    stop_times = [parse_time(e.get("at")) for e in stops]
    started = min((t for t in starts if t), default=None)
    ended = max((t for t in stop_times if t), default=None)
    counted = [e["tokens"] for e in stops if isinstance(e.get("tokens"), dict)]
    tokens = sum(int(t.get("input") or 0) + int(t.get("output") or 0) for t in counted) if counted else None
    notes = []
    if tokens is None:
        notes.append("not available from Cursor")
    if any(e.get("event") == "subagent" for e in events):
        if CURSOR_STOP_COUNTS_SUBAGENTS is None:
            notes.append("whether sub-agents' tokens are counted was not seen")
        elif CURSOR_STOP_COUNTS_SUBAGENTS is False:
            notes.append("tokens leave sub-agents out")
    main = [e for e in events if not e.get("parent_agent_id")] or events

    def first(key):
        return next((e[key] for e in main if e.get(key)), None)

    def stamp(t):
        return t.isoformat(timespec="seconds").replace("+00:00", "Z") if t else None

    return {"started": stamp(started), "ended": stamp(ended),
            "seconds": (ended - started).total_seconds() if started and ended else None,
            "tokens": tokens, "tokens_note": "; ".join(notes) or None,
            "compacted": any(e.get("event") == "compact" for e in events),
            "model": first("model"), "harness_version": first("cursor_version"),
            "transcript_path": next((e["transcript_path"] for e in reversed(main) if e.get("transcript_path")), None)}


def latest_run(workspace):
    """The `<run>` folder of the store under the workspace that was last written, or None when no run was started."""
    store = os.path.join(workspace, ".atomic-decompose")
    runs = [os.path.join(store, d) for d in (os.listdir(store) if os.path.isdir(store) else [])
            if os.path.isfile(os.path.join(store, d, "state.json"))]
    return max(runs, key=lambda d: os.path.getmtime(os.path.join(d, "state.json"))) if runs else None


def load_json_or_none(path):
    try:
        data = json.loads(read(path))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def load_run(workspace):
    """(DM-3 state, DM-2 plan) of the latest run, each None when missing or torn. The plan is the engine's last
    accepted copy, else the agent's file."""
    run = latest_run(workspace)
    if not run:
        return None, None
    plan = load_json_or_none(os.path.join(run, "plan.accepted.json")) or load_json_or_none(os.path.join(run, "plan.json"))
    return load_json_or_none(os.path.join(run, "state.json")), plan


def store_state(workspace):
    """(a run was started, the run's DM-3 status or None) from the saved store."""
    run = latest_run(workspace)
    if not run:
        return False, None
    state = load_json_or_none(os.path.join(run, "state.json"))
    return True, state.get("status") if state else None


def engine_version(skill_dir):
    try:
        found = re.search(r'^VERSION = "([^"]+)"', read(os.path.join(skill_dir, "scripts", "decompose.py")), re.M)
    except OSError:
        return None
    return found.group(1) if found else None


def skill_commit(skill_dir):
    """The commit the skill was copied from, `-dirty` when the folder differs from it; None outside a git checkout."""
    try:
        head = subprocess.run(["git", "-C", skill_dir, "rev-parse", "HEAD"], capture_output=True, text=True)
        if head.returncode != 0:
            return None
        dirty = subprocess.run(["git", "-C", skill_dir, "status", "--porcelain", "--", "."], capture_output=True, text=True)
    except OSError:
        return None
    return head.stdout.strip() + ("-dirty" if dirty.stdout.strip() else "")


def run_flags(workspace, arm, compacted):
    """DM-12 `one_pass` and `ended_with_report` from the store (TDD §5, flow "Run and score the tests", step 5)."""
    started, status = store_state(workspace) if arm == "system" else (False, None)
    if arm == "system":
        return not compacted and not started, (status == "ended") if started else None
    return not compacted, None


def dm12(pre, **fields):
    """A DM-12 record for the trial `prepare` recorded in `pre`, every field present; `fields` fill the measured ones."""
    record = {"pair": pre.get("pair"), "task": pre.get("task"), "arm": pre.get("arm"), "n": pre.get("n"),
              "attempt": pre.get("attempt"), "settings": pre.get("settings"), "model": None, "model_version": None,
              "harness": None, "harness_version": None, "engine_version": pre.get("engine_version"), "image": None,
              "started": None, "ended": None, "seconds": None, "tokens": None, "tokens_note": None, "one_pass": None,
              "ended_with_report": None, "interrupt": False, "interrupted_at": None, "cut_off": False,
              "commit": pre.get("commit"), "left_out": None}
    unknown = set(fields) - set(record)
    if unknown:
        raise ValueError(f"not DM-12 fields: {sorted(unknown)}")
    record.update(fields)
    return record


def write_trial(trial, record, dry_run=False, say=print):
    path = os.path.join(trial, "trial.json")
    say(f"{'would write' if dry_run else 'wrote'} {path}")
    if dry_run:
        say(dump(record).rstrip("\n"))
    else:
        write(path, dump(record))
    return record


def cursor_record(trial, pre, left_out=None, cut_off=False, model_version=None, interrupt=False, interrupted_at=None):
    """The DM-12 record of a Cursor run from DM-14 and the store; the transcript path it names rides along."""
    events = read_observations(os.path.join(trial, "observe.jsonl"))
    if not events and left_out is None:
        raise Refusal("no-observe", f"{os.path.join(trial, 'observe.jsonl')} holds no event: the observer did not run. "
                                    f"Make the run again, or record why with --left-out")
    got = measure(events)
    one_pass, ended_with_report = run_flags(os.path.join(trial, "workspace"), pre.get("arm"), got["compacted"])
    record = dm12(pre, model=got["model"], model_version=model_version or got["model"], harness="cursor",
                  harness_version=got["harness_version"], started=got["started"], ended=got["ended"],
                  seconds=got["seconds"], tokens=got["tokens"], tokens_note=got["tokens_note"], one_pass=one_pass,
                  ended_with_report=ended_with_report, interrupt=interrupt, interrupted_at=interrupted_at,
                  cut_off=bool(cut_off), left_out=left_out.strip() if left_out else None)
    return record, got["transcript_path"]


def check_collectable(trial):
    """The trial's prepare.json; refuses a folder `prepare` did not make or one already collected."""
    pre_path = os.path.join(trial, "prepare.json")
    if not os.path.isfile(pre_path):
        raise Refusal("no-trial", f"{trial} was not made by `prepare` ({pre_path} is missing)")
    if os.path.exists(os.path.join(trial, "trial.json")):
        raise Refusal("collected", f"{trial} already holds trial.json: a run is collected once; a run made again is the "
                                   f"next --attempt")
    return read_json(pre_path, "prepare")


def collect(pair, task_id, arm, n, out, attempt=1, left_out=None, cut_off=False, model_version=None, dry_run=False,
            say=print):
    """Write <trial>/trial.json (DM-12) for a Cursor run the owner made by hand. Returns the record."""
    trial = trial_folder(out, pair, task_id, arm, n, attempt)
    pre = check_collectable(trial)
    if left_out is not None and not left_out.strip():
        raise Refusal("usage", "--left-out needs the reason the run is left out")
    if pre.get("pair") != "cursor":
        raise Refusal("usage", "`collect` is for the Cursor pair; a Pi trial is collected by `run`")
    record, transcript = cursor_record(trial, pre, left_out, cut_off, model_version)
    if transcript and os.path.isfile(transcript):
        say(f"{'would copy' if dry_run else 'copied'} {transcript} to {os.path.join(trial, 'transcript')}")
        if not dry_run:
            shutil.copyfile(transcript, os.path.join(trial, "transcript"))
    return write_trial(trial, record, dry_run, say)


# ------------------------------------------------------------------ the container engine (Pi pair, DD-14, DD-18)

def docker(*args, stream=False, input=None, timeout=600):
    """The container engine. Returns the finished process, or with `stream` the lines of its standard output as they
    come. `run` and `interrupt` take this as a parameter, so the self-test passes a fake."""
    command = ["docker", *args]
    if stream:
        p = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                             errors="replace")
        return p.stdout
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", input=input,
                          timeout=timeout)


def host_port(url):
    """`host:port` of an http address. The gate carries plain HTTP alone (the Host rewrite in FORWARD cannot see into
    TLS), so an https address is refused."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "http" or not u.hostname:
        raise Refusal("usage", f"{url!r} is not an http address: the gate forwards plain HTTP (DD-18)")
    return f"{u.hostname}:{u.port or 80}"


def seal(tag, image, base_url, wiki_url, docker=docker):
    """DD-18: a network without a way out, and the gate that passes on exactly two things: the model host as
    `gate:8001` and the Wikipedia copy as `gate:8002`. Returns (net, gate); `unseal` removes them. A step that fails
    removes what was made and refuses. `host.docker.internal` is given to the gate so a model served on this machine
    is reached on Linux as on Docker Desktop."""
    net, gate = f"adt-net-{tag}", f"adt-gate-{tag}"
    steps = (("network", "create", "--internal", net),
             ("run", "-d", "--name", gate, "--add-host", "host.docker.internal:host-gateway", "--entrypoint", "python3",
              image, "-c", FORWARD, "8001=" + host_port(base_url) + ",http", "8002=" + host_port(wiki_url)),
             ("network", "connect", "--alias", "gate", net, gate))
    for step in steps:
        r = docker(*step)
        if r.returncode != 0:
            unseal(net, gate, docker)
            raise Refusal("seal", f"docker {' '.join(step[:2])} failed: {r.stderr.strip()[:300]}")
    return net, gate


def unseal(net, gate, docker=docker):
    docker("rm", "-f", gate)
    docker("network", "rm", net)


def probe_sealed(net, image, base_url, docker=docker):
    """{"model", "wiki", "sealed"} as a container on the net sees them: "answers" / "yes" when all is well."""
    r = docker("run", "--rm", "--network", net, "--entrypoint", "python3", image, "-c", PROBE,
               urllib.parse.urlsplit(base_url).path.rstrip("/"), timeout=120)
    seen = dict(line.split(" ", 1) for line in r.stdout.splitlines() if " " in line)
    return {key: seen.get(key, f"not seen: {(r.stderr or r.stdout).strip()[-200:]}") for key in ("model", "wiki", "sealed")}


def check_probe(seen):
    bad = [f"{k}: {v}" for k, v in seen.items() if v != ("yes" if k == "sealed" else "answers")]
    if bad:
        raise Refusal("seal", "the sealed network is not right (DD-18): " + "; ".join(bad)
                      + ". The model (--base-url) and the Wikipedia copy (--wiki-url) must answer, and nothing else")


def image_id(image, docker=docker):
    """The id the engine reports for the image, or None when the machine does not hold it."""
    if not image:
        return None
    r = docker("image", "inspect", "--format", "{{.Id}}", image)
    return r.stdout.strip() or None if r.returncode == 0 else None


def sealed_models(base_url, model):
    """The trial's models.json as the container sees it: the same provider and model, reached through the gate."""
    path = urllib.parse.urlsplit(base_url).path.rstrip("/")
    return {"providers": {"trial": {"baseUrl": "http://gate:8001" + path, "api": "openai-completions",
                                    "apiKey": "$OPENAI_API_KEY", "models": [{"id": model}]}}}


def mount(host, guest, read_only=False):
    return ["-v", f"{os.path.abspath(host)}:{guest}" + (":ro" if read_only else "")]


def start_box(name, image, net, trial, install, docker=docker):
    """A container of the image on the sealed net with the trial mounted, `wiki` in place and Pi Web running. With
    `install` (the system arm) the copied engine's `install pi` runs first, so the hook holds the container's paths.
    The key is passed by name alone (`-e OPENAI_API_KEY`)."""
    r = docker("run", "-d", "--name", name, "--network", net, "-w", WORK,
               *mount(os.path.join(trial, "workspace"), WORK), *mount(os.path.join(trial, "agent"), AGENT),
               *mount(os.path.join(trial, "models.sealed.json"), AGENT + "/models.json", read_only=True),
               "-e", f"PI_CODING_AGENT_DIR={AGENT}", "-e", "PI_OFFLINE=1", "-e", "PI_WEB_IDLE_TIMEOUT_MS=0",
               "-e", "WIKI_URL=http://gate:8002", "-e", "OPENAI_API_KEY", image, "sleep", "infinity")
    if r.returncode != 0:
        raise Refusal("harness", f"the container did not start: {r.stderr.strip()[:300]}")
    cid = name
    steps = [("cp", WIKI, f"{cid}:/usr/local/bin/wiki"), ("exec", "-u", "root", cid, "chmod", "755", "/usr/local/bin/wiki")]
    if install:
        steps.append(("exec", cid, "python3", f"{AGENT}/skills/atomic-decompose/scripts/decompose.py", "install", "pi",
                      "--agent-dir", AGENT))
    steps.append(("exec", "-d", "-w", "/app", cid, "node", "bin/pi-web.js"))
    for step in steps:
        r = docker(*step)
        if r.returncode != 0:
            raise Refusal("harness", f"docker {' '.join(step[:2])} failed in the container: "
                                     f"{(r.stderr or r.stdout).strip()[-300:]}")
    return cid


def api(cid, method, path, body=None, timeout=60, docker=docker):
    """(status, parsed body or None) of one request to Pi Web, made from inside the container (API-11). A request
    that cannot be made is a harness failure."""
    r = docker("exec", "-i", cid, "python3", "-c", HTTP, method, path, str(timeout),
               input=json.dumps(body) if body is not None else "", timeout=timeout + 30)
    if r.returncode != 0:
        raise Refusal("harness", f"{method} {path} could not be made: {(r.stderr or r.stdout).strip()[-300:]}")
    status, _, text = r.stdout.partition("\n")
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    return int(status) if status.strip().isdigit() else 0, data if isinstance(data, dict) else None


def wait_routes(cid, docker=docker, tries=90, pause=1.0):
    """Pi Web answers `GET /api/sessions` (API-11) within `tries` seconds, else a harness failure."""
    last = None
    for _ in range(tries):
        try:
            status, _ = api(cid, "GET", "/api/sessions", timeout=10, docker=docker)
        except Refusal as e:
            status, last = 0, str(e)
        if status == 200:
            return
        time.sleep(pause)
    raise Refusal("harness", f"Pi Web did not answer GET /api/sessions in the container within {tries} tries: {last or status}")


def harness_version(cid, docker=docker):
    """Pi Web's version as the image reports it, with the Pi package's when readable."""
    versions = []
    for path in ("/app/package.json", "/app/node_modules/@earendil-works/pi-coding-agent/package.json"):
        r = docker("exec", cid, "cat", path)
        found = load_json_or_none_text(r.stdout) if r.returncode == 0 else None
        versions.append((found or {}).get("version"))
    if not versions[0]:
        return None
    return versions[0] + (f" (pi {versions[1]})" if versions[1] else "")


def load_json_or_none_text(text):
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


# ------------------------------------------------------------------ one Pi Web session (API-11)

def stream_events(lines, tick=1.0):
    """The events of a server-sent stream, parsed one at a time from an iterable of lines read in a thread, with None
    each `tick` seconds while nothing came, so the caller can look at the cut file and the store meanwhile."""
    q, end = queue.Queue(), object()

    def pump():
        try:
            for line in lines:
                q.put(line)
        finally:
            q.put(end)

    threading.Thread(target=pump, daemon=True).start()
    while True:
        try:
            line = q.get(timeout=tick)
        except queue.Empty:
            yield None
            continue
        if line is end:
            return
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield event


def wait_settled(events, cut=None, watch=None):
    """How a run ended (API-11). `events` yields the stream's events, None for a quiet moment. "settled" at
    `agent_settled` with no `subagentsActive`; "cut" when the file `cut` is there (the owner ran `cut`); "watched" when
    `watch()` says so (the interruption test's moment); "closed" when the stream ends first (FR-11: harness failed)."""
    for event in events:
        if cut and os.path.exists(cut):
            return "cut"
        if watch and watch():
            return "watched"
        if event is None:
            continue
        kind = event.get("type")
        if kind == "agent_settled" and not event.get("subagentsActive"):
            return "settled"
        if kind in ("session_ended", "startup_error"):  # Pi Web closes the stream after either
            return "closed"
    return "closed"


def pi_session(cid, model, prompt, cut, watch=None, docker=docker, tick=1.0):
    """One session: make it with the trial's model, open the event stream, send the task text as the one prompt
    (FR-4), wait. Returns (outcome, session id, started, ended)."""
    status, data = api(cid, "POST", "/api/agent/new", {"cwd": WORK, "type": "ensure_session", "provider": "trial",
                                                       "modelId": model}, timeout=120, docker=docker)
    sid = (data or {}).get("sessionId")
    if status != 200 or not sid:
        raise Refusal("harness", f"POST /api/agent/new answered {status}: {json.dumps(data)[:300]}")
    given = (data or {}).get("model") or {}
    if given.get("modelId") != model:
        raise Refusal("harness", f"the new session was given the model {given!r}, not {model!r}")
    events = stream_events(docker("exec", cid, "python3", "-c", STREAM, f"/api/agent/{sid}/events", stream=True), tick)
    for _ in range(int(60 / tick)):  # the stream says `connected` first; the prompt waits for it, so no event is missed
        first = next(events, None)
        if first is not None:
            break
    if not first or first.get("type") != "connected":
        raise Refusal("harness", f"the event stream did not open: {json.dumps(first)[:300]}")
    started = now()
    status, data = api(cid, "POST", f"/api/agent/{sid}", {"type": "prompt", "message": prompt}, timeout=300, docker=docker)
    if status != 200 or not (data or {}).get("success"):
        raise Refusal("harness", f"the prompt was not accepted ({status}): {json.dumps(data)[:300]}")
    return wait_settled(events, cut, watch), sid, started, now()


def session_family(cid, sid, docker=docker):
    """The run's session and its sub-agent sessions, which `GET /api/sessions` lists with their parent (API-11)."""
    _, data = api(cid, "GET", "/api/sessions", docker=docker)
    listed = [s for s in (data or {}).get("sessions") or [] if isinstance(s, dict)]
    ids, grew = {sid}, True
    while grew:
        grew = False
        for s in listed:
            relation = s.get("relation") or {}
            if relation.get("kind") == "subagent" and relation.get("parentSessionId") in ids and s.get("id") not in ids:
                ids.add(s["id"])
                grew = True
    return [sid] + sorted(ids - {sid})


def save_sessions(cid, sid, trial, docker=docker):
    """Copy the session files of the run and its sub-agents to <trial>/transcript and sum `input` + `output` of their
    `stats.tokens` (API-11). Returns (tokens, the run's own session file on this machine or None)."""
    tokens, own = 0, None
    folder = os.path.join(trial, "transcript")
    os.makedirs(folder, exist_ok=True)
    for member in session_family(cid, sid, docker):
        status, data = api(cid, "GET", f"/api/sessions/{member}?tail=1000", docker=docker)
        if status != 200 or not data:
            raise Refusal("harness", f"GET /api/sessions/{member} answered {status}")
        counted = (data.get("stats") or {}).get("tokens") or {}
        tokens += int(counted.get("input") or 0) + int(counted.get("output") or 0)
        path = data.get("filePath")
        if path:
            target = os.path.join(folder, f"{member}.jsonl")
            if docker("cp", f"{cid}:{path}", target).returncode == 0 and member == sid:
                own = target
    return tokens, own


def compacted(session_file):
    """Whether the session file holds a `compaction` entry (Pi 1.10.0 docs/session-format.md)."""
    if not session_file or not os.path.isfile(session_file):
        return False
    for line in read(session_file).splitlines():
        try:
            if json.loads(line).get("type") == "compaction":
                return True
        except (ValueError, AttributeError):
            continue
    return False


# ------------------------------------------------------------------ run (Pi: prepare, start, wait, collect)

def box_tag(trial):
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", f"{os.path.basename(os.path.dirname(trial))}-{os.path.basename(trial)}")[:40] \
        + f"-{os.getpid()}"


def pi_trial(trial, image, base_url, model, wiki_url, docker=docker, say=print, watch=None, interrupt=False, tick=1.0):
    """Run a prepared Pi trial in a sealed container and write its DM-12 (TDD §5, flow "Run and score the tests",
    steps 3 and 5; with `watch`, the interruption test of step 6). The container and the network are removed whatever
    happens; a harness or machine failure is recorded as `left_out`."""
    pre = read_json(os.path.join(trial, "prepare.json"), "prepare")
    arm, prompt, cut = pre["arm"], pre["prompt"], os.path.join(trial, "cut")
    write(os.path.join(trial, "models.sealed.json"), dump(sealed_models(base_url, model)))
    tag, boxes, net, gate = box_tag(trial), [], None, None
    got = {"started": None, "ended": None, "tokens": None, "tokens_note": None, "harness_version": None, "cut_off": False,
           "left_out": None, "interrupted_at": None, "compacted": False}
    try:
        net, gate = seal(tag, image, base_url, wiki_url, docker)
        check_probe(probe_sealed(net, image, base_url, docker))
        cid = start_box(f"adt-pi-{tag}", image, net, trial, arm == "system", docker)
        boxes.append(cid)
        wait_routes(cid, docker)
        got["harness_version"] = harness_version(cid, docker)
        say(f"Pi Web {got['harness_version']} is up in {cid}; sending the prompt")
        outcome, sid, got["started"], ended = pi_session(cid, model, prompt, cut, watch, docker, tick)
        runs = []
        if outcome == "watched":
            got["interrupted_at"] = kill_moment(trial, say)
            runs.append(save_sessions(cid, sid, trial, docker))
            docker("rm", "-f", cid)
            boxes.remove(cid)
            cid = start_box(f"adt-pi-{tag}-2", image, net, trial, False, docker)
            boxes.append(cid)
            wait_routes(cid, docker)
            say("the harness was ended and started again on the same workspace; sending the same text to a new session")
            outcome, sid, _, ended = pi_session(cid, model, prompt, cut, None, docker, tick)
        got["ended"], got["cut_off"] = ended, outcome == "cut"
        if outcome == "closed":
            got["left_out"] = "harness failed: the event stream closed before the run settled"
        elif outcome == "settled" and watch and not got["interrupted_at"]:
            got["left_out"] = NOT_INTERRUPTED
        try:
            runs.append(save_sessions(cid, sid, trial, docker))
        except Refusal as e:
            got["left_out"] = got["left_out"] or f"harness failed: {e}"
            got["tokens_note"] = f"not read: {e}"
        if runs:
            got["tokens"] = sum(tokens for tokens, _ in runs)
            got["compacted"] = any(compacted(own) for _, own in runs)
    except Refusal as e:
        got["left_out"] = f"harness failed: {e}"
        say(f"ERROR [{e.code}] {e}")
    finally:
        for cid in boxes:
            docker("rm", "-f", cid)
        if net:
            unseal(net, gate, docker)
    if got["started"] and got["ended"]:
        seconds = (parse_time(got["ended"]) - parse_time(got["started"])).total_seconds()
    else:
        seconds = None
    one_pass, ended_with_report = run_flags(os.path.join(trial, "workspace"), arm, got["compacted"])
    record = dm12(pre, model=model, model_version=model, harness=HARNESS, harness_version=got["harness_version"],
                  image=image_id(image, docker), started=got["started"], ended=got["ended"], seconds=seconds,
                  tokens=got["tokens"], tokens_note=got["tokens_note"], one_pass=one_pass,
                  ended_with_report=ended_with_report, interrupt=interrupt, interrupted_at=got["interrupted_at"],
                  cut_off=got["cut_off"], left_out=got["left_out"])
    write_trial(trial, record, say=say)
    if record["left_out"]:
        say(f"Left out: {record['left_out']}")
    return record


def kill_moment(trial, say=print):
    """Step 6: copy the run's state to <trial>/state-at-kill.json; returns the time of the copy (DM-12 `interrupted_at`)."""
    run = latest_run(os.path.join(trial, "workspace"))
    at = now()
    shutil.copyfile(os.path.join(run, "state.json"), os.path.join(trial, "state-at-kill.json"))
    say(f"the moment came at {at}: state.json copied to {os.path.join(trial, 'state-at-kill.json')}")
    return at


def should_interrupt(state, plan):
    """Step 6 (FR-14): one `do` part is `done` or `reported` and another `do` part is `running`. The states are DM-3
    `parts`; the kinds are DM-2's, so a part the plan does not list as `do` does not count."""
    kinds = {p.get("id"): p.get("kind") for p in (plan or {}).get("parts") or [] if isinstance(p, dict)}
    states = [v.get("state") for k, v in ((state or {}).get("parts") or {}).items()
              if kinds.get(k) == "do" and isinstance(v, dict)]
    return "running" in states and any(s in ("done", "reported") for s in states)


def require_image(image, docker=docker):
    """API-12: a real Pi run refuses a missing --image and an image the machine does not hold."""
    if not image:
        raise Refusal("no-image", "a Pi run needs --image: the image with Python the owner built from "
                                  "Dockerfile.pi-python (DD-28), the same in both arms")
    found = image_id(image, docker)
    if not found:
        raise Refusal("image-missing", f"the machine does not hold the image {image!r}: build it from Dockerfile.pi-python "
                                       f"(DD-28) before the network is sealed")
    return found


def check_pi_run(pair, wiki_url, dry_run):
    if pair != "pi":
        raise Refusal("usage", "`run` drives the Pi pair alone; a Cursor trial is `prepare`, then the owner runs the task by "
                               "hand in the desktop app, then `collect`")
    if not wiki_url:
        raise Refusal("usage", "a Pi run needs --wiki-url: the offline Wikipedia copy, set as WIKI_URL in both arms")
    if not dry_run and not os.environ.get("OPENAI_API_KEY"):
        raise Refusal("key", "set OPENAI_API_KEY in the environment (a dummy value when the host wants no key): it is passed "
                             "to the container by name and never written down")


def run(pair, task_id, arm, n, out, attempt=1, one_pass=None, subagents=None, base_url=None, model=None, wiki_url=None,
        image=None, tasks_dir=TASKS, skill_dir=SKILL, home=None, docker=docker, dry_run=False, say=print, tick=1.0):
    """Pi: prepare, start, wait, collect (API-12). Returns the DM-12 record, or the dry run's report."""
    check_pi_run(pair, wiki_url, dry_run)
    options = dict(one_pass=one_pass, subagents=subagents, base_url=base_url, model=model, tasks_dir=tasks_dir,
                   skill_dir=skill_dir, home=home)
    if dry_run:
        return dry_run_pi(task_id, arm, image, wiki_url, options, docker, say)
    require_image(image, docker)
    trial = prepare("pi", task_id, arm, n, out, attempt=attempt, say=say, **options)
    return pi_trial(trial, image, base_url, model, wiki_url, docker, say, tick=tick)


# ------------------------------------------------------------------ run --dry-run (Pi)

CHECKS = ("python in the image", "model host through the gate", "Wikipedia copy through the gate", "sealed, no way out",
          "Pi Web routes", "new session's model", "Pi hook loaded")


def container_checks(trial, arm, image, base_url, model, wiki_url, docker=docker):
    """API-12: what the dry run sees in a container of the image on the sealed network; each check "not made" after the
    first that fails. Nothing of the trial is kept by the caller."""
    seen = {k: "not made" for k in CHECKS}
    write(os.path.join(trial, "models.sealed.json"), dump(sealed_models(base_url, model)))
    tag, net, gate, cid = "dry-" + box_tag(trial), None, None, None
    try:
        net, gate = seal(tag, image, base_url, wiki_url, docker)
        probe = probe_sealed(net, image, base_url, docker)
        seen["model host through the gate"], seen["Wikipedia copy through the gate"] = probe["model"], probe["wiki"]
        seen["sealed, no way out"] = probe["sealed"]
        r = docker("run", "--rm", "--network", net, "--entrypoint", "python3", image, "--version")
        seen["python in the image"] = f"yes, {r.stdout.strip() or r.stderr.strip()}" if r.returncode == 0 else "NO (DD-28)"
        if r.returncode != 0:
            return seen
        cid = start_box(f"adt-pi-{tag}", image, net, trial, arm == "system", docker)
        wait_routes(cid, docker)
        seen["Pi Web routes"] = f"answer (Pi Web {harness_version(cid, docker)})"
        status, data = api(cid, "POST", "/api/agent/new", {"cwd": WORK, "type": "ensure_session", "provider": "trial",
                                                           "modelId": model}, timeout=120, docker=docker)
        given = ((data or {}).get("model") or {}).get("modelId")
        seen["new session's model"] = f"{given!r}, as --model" if given == model else f"{given!r}, NOT --model {model!r} ({status})"
        if arm == "system":
            marker = os.path.join(trial, "agent", "extensions", "atomic-decompose.loaded")
            seen["Pi hook loaded"] = f"yes, at {read(marker).strip()}" if os.path.isfile(marker) else f"NO: {marker} was not written"
        else:
            seen["Pi hook loaded"] = "not asked in the bare arm"
    except Refusal as e:
        seen["stopped"] = f"[{e.code}] {e}"
    finally:
        if cid:
            docker("rm", "-f", cid)
        if net:
            unseal(net, gate, docker)
    return seen


def dry_run_pi(task_id, arm, image, wiki_url, options, docker=docker, say=print, name=None):
    """API-12: the prompt the run would send and what the container shows; no trial is made. The scratch trial is made
    by `prepare` in a temporary folder and removed."""
    scratch = tempfile.mkdtemp(prefix="adt-dry-")
    try:
        trial = prepare("pi", task_id, arm, 1, scratch, say=lambda *_: None, name=name, **options)
        pre = read_json(os.path.join(trial, "prepare.json"), "prepare")
        found = image_id(image, docker)
        say(f"Dry run of a Pi {arm} trial of {task_id}: no trial is made")
        say(f"image {image or '(none: give --image)'}: {found or 'missing on this machine (DD-28)'}")
        seen = container_checks(trial, arm, image, options["base_url"], options["model"], wiki_url, docker) if found \
            else {k: "not made" for k in CHECKS}
        for key in CHECKS:
            say(f"{key}: {seen[key]}")
        if "stopped" in seen:
            say(f"stopped at: {seen['stopped']}")
        say("Prompt:\n---\n" + pre["prompt"].rstrip("\n"))
        return seen
    finally:
        shutil.rmtree(scratch, ignore_errors=True)  # only the folder mkdtemp made above


# ------------------------------------------------------------------ cut (API-12)

def cut(pair, task_id, arm, n, out, attempt=1, interrupt=False, dry_run=False, say=print):
    """Write <trial>/cut: the `run` waiting on that trial ends the container and collects what the run left (DM-12
    `cut_off`). Refuses a trial folder that is not there or is already collected."""
    trial = os.path.join(out, pair, task_id, f"interrupt-{attempt}") if interrupt else trial_folder(out, pair, task_id, arm, n, attempt)
    if not os.path.isdir(trial):
        raise Refusal("no-trial", f"there is no trial folder at {trial}")
    if os.path.exists(os.path.join(trial, "trial.json")):
        raise Refusal("collected", f"{trial} already holds trial.json: the run has ended, there is nothing to cut")
    path = os.path.join(trial, "cut")
    say(f"{'would write' if dry_run else 'wrote'} {path}")
    if not dry_run:
        write(path, now() + "\n")
    return path


# ------------------------------------------------------------------ interrupt (FR-14; step 6)

def interrupt(pair, task_id, out, attempt=1, subagents=None, base_url=None, model=None, wiki_url=None, image=None,
              tasks_dir=TASKS, skill_dir=SKILL, home=None, docker=docker, ask=input, dry_run=False, say=print, tick=1.0):
    """The interruption test: the system arm, n 1, `one_pass` = `always`, in `<out>/<pair>/<task id>/interrupt-<attempt>/`.
    Pi: as `run`, ending the harness at the watched moment and starting it again. Cursor: prepare, watch the store, tell
    the owner, collect on the owner's word (`ask` reads a line of standard input)."""
    if pair not in PAIRS:
        raise Refusal("usage", "--pair pi|cursor")
    task = find_task(tasks_dir, task_id)
    if task["set"] == "judged":
        raise Refusal("judged", f"{task_id} is a judged task: the interruption test runs on the tuning set alone (FR-7)")
    name = f"interrupt-{attempt}"
    options = dict(one_pass="always", subagents=subagents, base_url=base_url, model=model, tasks_dir=tasks_dir,
                   skill_dir=skill_dir, home=home)
    if pair == "pi":
        check_pi_run(pair, wiki_url, dry_run)
        if dry_run:
            return dry_run_pi(task_id, "system", image, wiki_url, options, docker, say, name=name)
        require_image(image, docker)
        trial = prepare("pi", task_id, "system", 1, out, attempt=attempt, say=say, name=name, **options)
        workspace = os.path.join(trial, "workspace")
        record = pi_trial(trial, image, base_url, model, wiki_url, docker, say, tick=tick, interrupt=True,
                          watch=lambda: should_interrupt(*load_run(workspace)))
    else:
        trial = prepare("cursor", task_id, "system", 1, out, attempt=attempt, dry_run=dry_run, say=say, name=name, **options)
        if dry_run:
            return None
        record = interrupt_cursor(trial, ask, say, tick)
    if record["left_out"] == NOT_INTERRUPTED:
        say(f"The run settled before the moment came. The next attempt: trial.py interrupt --pair {pair} --task {task_id} "
            f"--attempt {attempt + 1} --out {out} (with the same options)")
    return record


def interrupt_cursor(trial, ask=input, say=print, tick=1.0):
    """Cursor: watch the store until the moment, make the copy, have the owner close and reopen the app, collect when the
    owner says the new chat is at rest. The owner presses Enter before the moment when the first chat has rested."""
    workspace = os.path.join(trial, "workspace")
    pre = read_json(os.path.join(trial, "prepare.json"), "prepare")
    said = queue.Queue()  # one reader of standard input: the owner's Enter, whichever of the two it means
    threading.Thread(target=lambda: said.put(ask("")), daemon=True).start()
    say("Watching the store for the moment (one part done or reported, another running). If the chat rests before it, "
        "press Enter.")
    while not should_interrupt(*load_run(workspace)):
        if not said.empty():
            record, _ = cursor_record(trial, pre, left_out=NOT_INTERRUPTED, interrupt=True)
            return write_trial(trial, record, say=say)
        time.sleep(tick)
    at = kill_moment(trial, say)
    say("Close the Cursor app now. Then open it again, open the same folder, start a new chat with the same model and paste "
        "the same text (above). Press Enter when that chat is at rest.")
    said.get()
    record, transcript = cursor_record(trial, pre, interrupt=True, interrupted_at=at)
    if transcript and os.path.isfile(transcript):
        shutil.copyfile(transcript, os.path.join(trial, "transcript"))
    return write_trial(trial, record, say=say)


# ------------------------------------------------------------------ command line

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("freeze", help="fix the judged set and the size bounds (DM-11)")
    for size in SIZES:
        s.add_argument(f"--{size}", nargs=2, type=int, metavar=("MIN", "MAX"), help=f"listed parts of a {size} task")
    s.add_argument("--replace", nargs=2, metavar=("OLD", "NEW"), help="replace one judged task (needs --why)")
    s.add_argument("--why", help="the reason for --replace")
    s.add_argument("--tasks", default=TASKS, help=argparse.SUPPRESS)
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_freeze)
    for name, fn, text in (("prepare", cmd_prepare, "make a clean trial workspace for one arm"),
                           ("collect", cmd_collect, "Cursor: write the trial record after the owner ran the task by hand")):
        s = sub.add_parser(name, help=text)
        s.add_argument("--pair", required=True, choices=PAIRS)
        s.add_argument("--task", required=True, help="the task id: its folder's name")
        s.add_argument("--arm", required=True, choices=ARMS)
        s.add_argument("--n", required=True, type=int, choices=(1, 2), help="which of the two like runs")
        s.add_argument("--attempt", type=int, default=1, help="above 1 when an earlier attempt was left out")
        s.add_argument("--out", required=True, help="the folder that holds every trial, outside the repository")
        if name == "prepare":
            s.add_argument("--one-pass", choices=ONE_PASS, help="system arm: the engine's one_pass setting")
            s.add_argument("--subagents", type=int, help="Pi: both arms; Cursor: the system arm")
            s.add_argument("--base-url", help="Pi: the model host")
            s.add_argument("--model", help="Pi: the model id")
            s.add_argument("--tasks", default=TASKS, help=argparse.SUPPRESS)
            s.add_argument("--skill", default=SKILL, help=argparse.SUPPRESS)
            s.add_argument("--home", help=argparse.SUPPRESS)
            s.add_argument("--python", help=argparse.SUPPRESS)
        else:
            s.add_argument("--left-out", metavar="REASON", help="the harness, the machine or the web failed the run")
            s.add_argument("--cut-off", action="store_true", help="the owner ended a run that would not stop")
            s.add_argument("--model-version", help="when Cursor's model name is not the version to record")
        s.add_argument("--dry-run", action="store_true")
        s.set_defaults(fn=fn)
    for name, fn, text in (("run", cmd_run, "Pi: prepare, start the sealed container, wait, collect (API-12)"),
                           ("cut", cmd_cut, "have the `run` waiting on a trial end its container and collect"),
                           ("interrupt", cmd_interrupt, "the interruption test: system arm, n 1, one_pass always (FR-14)")):
        s = sub.add_parser(name, help=text)
        s.add_argument("--pair", required=True, choices=PAIRS)
        s.add_argument("--task", required=True, help="the task id: its folder's name")
        if name != "interrupt":
            s.add_argument("--arm", required=True, choices=ARMS)
            s.add_argument("--n", required=True, type=int, choices=(1, 2), help="which of the two like runs")
        s.add_argument("--attempt", type=int, default=1, help="above 1 when an earlier attempt was left out")
        s.add_argument("--out", required=True, help="the folder that holds every trial, outside the repository")
        if name == "cut":
            s.add_argument("--interrupt", action="store_true", help="the trial is the interruption test's")
        else:
            if name == "run":
                s.add_argument("--one-pass", choices=ONE_PASS, help="system arm: the engine's one_pass setting")
            s.add_argument("--subagents", type=int, help="Pi: both arms; Cursor: the system arm")
            s.add_argument("--base-url", help="Pi: the model host, an http address the gate forwards")
            s.add_argument("--model", help="Pi: the model id")
            s.add_argument("--wiki-url", help="Pi: the offline Wikipedia copy, an http address the gate forwards")
            s.add_argument("--image", help="Pi: the image built from Dockerfile.pi-python (DD-28)")
            s.add_argument("--tasks", default=TASKS, help=argparse.SUPPRESS)
            s.add_argument("--skill", default=SKILL, help=argparse.SUPPRESS)
            s.add_argument("--home", help=argparse.SUPPRESS)
        s.add_argument("--dry-run", action="store_true")
        s.set_defaults(fn=fn)
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except Refusal as e:
        print(f"ERROR [{e.code}] {e}", file=sys.stderr)
        return 2
    return 0


def cmd_freeze(a):
    given = {size: getattr(a, size) for size in SIZES if getattr(a, size) is not None}
    if given and set(given) != set(SIZES):
        raise Refusal("usage", "give all three bounds, --small, --medium and --large, or none to keep the record's")
    freeze(a.tasks, bounds=given or None, replace=a.replace, why=a.why, dry_run=a.dry_run)


def cmd_prepare(a):
    prepare(a.pair, a.task, a.arm, a.n, a.out, attempt=a.attempt, one_pass=a.one_pass, subagents=a.subagents,
            base_url=a.base_url, model=a.model, tasks_dir=a.tasks, skill_dir=a.skill, home=a.home, python=a.python,
            dry_run=a.dry_run)


def cmd_collect(a):
    collect(a.pair, a.task, a.arm, a.n, a.out, attempt=a.attempt, left_out=a.left_out, cut_off=a.cut_off,
            model_version=a.model_version, dry_run=a.dry_run)


def cmd_run(a):
    run(a.pair, a.task, a.arm, a.n, a.out, attempt=a.attempt, one_pass=a.one_pass, subagents=a.subagents,
        base_url=a.base_url, model=a.model, wiki_url=a.wiki_url, image=a.image, tasks_dir=a.tasks, skill_dir=a.skill,
        home=a.home, dry_run=a.dry_run)


def cmd_cut(a):
    cut(a.pair, a.task, a.arm, a.n, a.out, attempt=a.attempt, interrupt=a.interrupt, dry_run=a.dry_run)


def cmd_interrupt(a):
    interrupt(a.pair, a.task, a.out, attempt=a.attempt, subagents=a.subagents, base_url=a.base_url, model=a.model,
              wiki_url=a.wiki_url, image=a.image, tasks_dir=a.tasks, skill_dir=a.skill, home=a.home, dry_run=a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
