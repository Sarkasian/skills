#!/usr/bin/env python3
"""Trial runner for the atomic-decompose tests (TDD C-7, API-12).

  trial.py freeze --small MIN MAX --medium MIN MAX --large MIN MAX      fix the judged set (DM-11)
  trial.py prepare --pair pi|cursor --task <id> --arm system|bare --n 1|2 --out <dir> ...
  trial.py collect --pair cursor --task <id> --arm system|bare --n 1|2 --out <dir> [--left-out "<reason>"] [--cut-off]

Every command takes --dry-run: it prints what it would write and writes nothing. A refusal is printed as
`ERROR [code] what is wrong and what to do` on stderr and exits 2, with nothing changed. Standard library only;
runs on Python 3.9 and on Windows and macOS. The functions take explicit folders so the self-test can call them on
made-up ones; the command line fills in the repository's defaults.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
TASKS = os.path.join(REPO, "dev", "atomic-decompose", "tasks")
SKILL = os.path.join(REPO, "skills", "atomic-decompose")
OBSERVER = os.path.join(HERE, "observe.py")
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
            tasks_dir=TASKS, skill_dir=SKILL, home=None, python=None, observer=OBSERVER, dry_run=False, say=print):
    """Make <trial> for one arm (TDD §5, flow "Run and score the tests", step 2). Returns the trial folder."""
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
    trial = trial_folder(out, pair, task_id, arm, n, attempt)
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


def store_state(workspace):
    """(a run was started, the run's DM-3 status or None) from the saved store."""
    store = os.path.join(workspace, ".atomic-decompose")
    runs = [os.path.join(store, d, "state.json") for d in (os.listdir(store) if os.path.isdir(store) else [])
            if os.path.isfile(os.path.join(store, d, "state.json"))]
    if not runs:
        return False, None
    latest = max(runs, key=os.path.getmtime)
    try:
        status = json.loads(read(latest)).get("status")
    except (OSError, ValueError, AttributeError):
        status = None
    return True, status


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


def collect(pair, task_id, arm, n, out, attempt=1, left_out=None, cut_off=False, model_version=None, dry_run=False,
            say=print):
    """Write <trial>/trial.json (DM-12) for a Cursor run the owner made by hand. Returns the record."""
    trial = trial_folder(out, pair, task_id, arm, n, attempt)
    pre_path = os.path.join(trial, "prepare.json")
    if not os.path.isfile(pre_path):
        raise Refusal("no-trial", f"{trial} was not made by `prepare` ({pre_path} is missing)")
    if os.path.exists(os.path.join(trial, "trial.json")):
        raise Refusal("collected", f"{trial} already holds trial.json: a run is collected once; a run made again is the "
                                   f"next --attempt")
    if left_out is not None and not left_out.strip():
        raise Refusal("usage", "--left-out needs the reason the run is left out")
    pre = read_json(pre_path, "prepare")
    if pre.get("pair") != "cursor":
        raise Refusal("usage", "`collect` is for the Cursor pair; a Pi trial is collected by `run`")
    events = read_observations(os.path.join(trial, "observe.jsonl"))
    if not events and left_out is None:
        raise Refusal("no-observe", f"{os.path.join(trial, 'observe.jsonl')} holds no event: the observer did not run. "
                                    f"Make the run again, or record why with --left-out")
    got = measure(events)
    workspace = os.path.join(trial, "workspace")
    started, status = store_state(workspace) if arm == "system" else (False, None)
    if arm == "system":
        one_pass = not got["compacted"] and not started
        ended_with_report = (status == "ended") if started else None
    else:
        one_pass = not got["compacted"]
        ended_with_report = None
    record = {"pair": pair, "task": task_id, "arm": arm, "n": n, "attempt": attempt, "settings": pre.get("settings"),
              "model": got["model"], "model_version": model_version or got["model"], "harness": "cursor",
              "harness_version": got["harness_version"], "engine_version": pre.get("engine_version"), "image": None,
              "started": got["started"], "ended": got["ended"], "seconds": got["seconds"],
              "tokens": got["tokens"], "tokens_note": got["tokens_note"], "one_pass": one_pass,
              "ended_with_report": ended_with_report, "interrupt": False, "interrupted_at": None,
              "cut_off": bool(cut_off), "commit": pre.get("commit"),
              "left_out": left_out.strip() if left_out else None}
    transcript = got["transcript_path"]
    if transcript and os.path.isfile(transcript):
        say(f"{'would copy' if dry_run else 'copied'} {transcript} to {os.path.join(trial, 'transcript')}")
        if not dry_run:
            shutil.copyfile(transcript, os.path.join(trial, "transcript"))
    path = os.path.join(trial, "trial.json")
    say(f"{'would write' if dry_run else 'wrote'} {path}")
    if dry_run:
        say(dump(record).rstrip("\n"))
    else:
        write(path, dump(record))
    return record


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


if __name__ == "__main__":
    sys.exit(main())
