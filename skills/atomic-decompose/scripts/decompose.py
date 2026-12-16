#!/usr/bin/env python3
"""atomic-decompose: keeps a plan of small checked nodes on disk, hands them out and takes their results.

  decompose.py start --root <workspace> --plan <file>   check the plan and create the task
  decompose.py next   [--task <folder>]                 what to do now: a node's brief, a failed node, the review or the report
  decompose.py next --many N                            the same for sub-agents: up to N nodes at once, each for one sub-agent
  decompose.py done <id> [--task <folder>]              take the node's response, run its check, record the result
  decompose.py status [--task <folder>]                 where things stand; the command to run after a context refresh
  decompose.py plan [--stands] [--task <folder>]        apply the edited plan.json, or say the plan holds as it is
  decompose.py park <id>... --score N --why <text>      set follow-ups aside that the answer does not need

Without --task, the one task under ./.atomic-decompose/ is used.

The script never changes a file of the workspace. It writes only its own folder,
<root>/.atomic-decompose/<task>/, and runs the check commands of the plan in <root>.

A refusal is printed as `ERROR [code] message` on stderr and exits 2 (1 for a failed check).
AD_CHECK_TIMEOUT_S overrides the time limit of a check, for tests.
"""
# lint: no-dry-run: it writes only its own task folder, never a file of the workspace
import argparse
import atexit
import datetime
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time

VERSION = "0.8.2"
CHECK_TIMEOUT_S = 600
TRIES = 2          # checks a node may fail before the plan has to change
# The whole result is looked at twice at most before the report; a follow-up nobody has decided keeps the review
# open beyond that.
REVIEWS = 2
# A follow-up is added to the plan when its necessity score reaches the threshold, and parked below it.
# ponytail: the threshold rises one step per EVERY follow-ups added, from START to STOP. The settled design
# (PARE-BACK.md section 14) also steps it per hour of running time and scores the first plan; add both with stage 2.
START, STOP, EVERY = 5, 8, 5
FROM_MAX = 3     # follow-ups one node may take up, so that one node cannot clear the list
WHY_MIN = 15     # characters of a reason for parking
ANCHORS = ("10 the request names it; 8 a check stated in the request cannot pass without it; "
           "5 the answer is better with it; 2 pleasant to have")
RESULT_MAX = 1500  # characters of a response's Result; the detail belongs in files
TAIL_LINES, TAIL_CHARS = 30, 4000
HEADINGS = ("Result", "Evidence", "Not as expected", "Needs", "Follow up")
REPORTS = HEADINGS[2:4]  # what `done`, `status` and the review show until the plan has been looked at
NODE_KEYS = ("id", "title", "kind", "goal", "assumes", "depends", "files", "check_cmd", "check", "skill", "from")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*$")
NOTHING = re.compile(r"\W*(none|nothing|no|n/a)\W*$", re.I)


class Refusal(Exception):
    def __init__(self, code, message, exit_code=2):
        super().__init__(message)
        self.code, self.exit_code = code, exit_code


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def quote(text):
    return subprocess.list2cmdline([text]) if os.name == "nt" else shlex.quote(text)


def ad(task, *words):
    """One command of this script, as the agent should type it."""
    return " ".join(("python" if os.name == "nt" else "python3", quote(os.path.abspath(__file__))) + words
                    + ("--task", quote(task)))


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def write(path, text):
    """Whole file or nothing: a crash leaves the old file or the new one, never half of one."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def log(task, event, **more):
    with open(os.path.join(task, "log.jsonl"), "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"ts": now(), "event": event, **more}) + "\n")


# ------------------------------------------------------------------ the plan

def strings(value):
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() for v in value)


def plan_problems(plan):
    """Every reason the plan cannot be run, each with what to write instead. Ids are made strings in place."""
    if not isinstance(plan, dict):
        return ['the plan is not a JSON object: write {"question": "...", "nodes": [...]}']
    out = [f"unknown key `{k}` at the top (known: question, deliverable, context, nodes)" for k in plan
           if k not in ("question", "deliverable", "context", "nodes")]
    if "context" in plan and not (isinstance(plan["context"], str) and plan["context"].strip()):
        out.append("`context` must be text: what every node has to know about the job (tools, limits, where things are)")
    if "deliverable" in plan and not (isinstance(plan["deliverable"], str) and plan["deliverable"].strip()):
        out.append("`deliverable` must be the path of the file the finished work hands over, like \"report.md\"; "
                   "leave it out when there is no such file")
    elif isinstance(plan.get("deliverable"), str):
        plan["deliverable"] = d = plan["deliverable"].strip()
        if "`" in d or "\n" in d or ".atomic-decompose" in re.split(r"[\\/]", d):
            out.append("`deliverable` is a file of the workspace, not one in .atomic-decompose (the script writes its own "
                       "report there), and its name has no backtick or line break")
    if not (isinstance(plan.get("question"), str) and plan["question"].strip()):
        out.append("`question` is missing: the one question the finished work answers")
    nodes = plan.get("nodes")
    if not (isinstance(nodes, list) and nodes and all(isinstance(n, dict) for n in nodes)):
        return out + ["`nodes` is missing or empty: a list of objects, one per task"]
    seen = set()
    for n in nodes:
        if isinstance(n.get("id"), int) and not isinstance(n["id"], bool):
            n["id"] = str(n["id"])
        if isinstance(n.get("depends"), list):
            n["depends"] = [str(d) if isinstance(d, int) and not isinstance(d, bool) else d for d in n["depends"]]
        i = n.get("id")
        if not (isinstance(i, str) and ID.match(i)):
            out.append(f"a node has the id {i!r}: use a short string of letters, digits, `.`, `-` or `_`, like \"1\"")
            continue
        if i in seen:
            out.append(f"node {i}: the id is used twice")
        seen.add(i)
        out += [f"node {i}: unknown key `{k}` (known: {', '.join(NODE_KEYS)})" for k in n if k not in NODE_KEYS]
        if n.get("kind", "do") != "do":
            out.append(f"node {i}: kind `{n['kind']}` is not in this version; every node is a `do` node. "
                       "Split the work into `do` nodes now, or add them later with `plan`")
        for key in ("title", "goal"):
            if not (isinstance(n.get(key), str) and n[key].strip()):
                out.append(f"node {i}: `{key}` is missing")
        for key in ("assumes", "depends", "files", "from"):
            if key in n and not (strings(n[key]) or n[key] == []):
                out.append(f"node {i}: `{key}` must be a list of strings")
        if strings(n.get("from")) and len(n["from"]) > FROM_MAX:
            out.append(f"node {i}: `from` names {len(n['from'])} follow-ups; a node takes up {FROM_MAX} at most. "
                       "Give each piece of work its own node")
        if "skill" in n and not (isinstance(n["skill"], str) and n["skill"].strip()):
            out.append(f"node {i}: `skill` must be the name or path of a skill")
        cmd, points = n.get("check_cmd"), n.get("check")
        if (cmd is None) == (points is None):
            out.append(f"node {i}: give exactly one of `check_cmd` (a command that fails while the work is missing "
                       "or wrong) and `check` (a list of points the result is judged by)")
        elif cmd is not None and not (isinstance(cmd, str) and cmd.strip()):
            out.append(f"node {i}: `check_cmd` must be one command as a string")
        elif points is not None and not strings(points):
            out.append(f"node {i}: `check` must be a list of points, each a sentence")
    by_id = {n["id"]: n for n in nodes if isinstance(n.get("id"), str)}
    for i, n in by_id.items():
        for d in n["depends"] if strings(n.get("depends")) else []:
            if d == i or d not in by_id:
                out.append(f"node {i}: depends on {d!r}, which is " + ("itself" if d == i else "not a node of the plan"))
    if not out:
        state = {}  # 1: being walked, 2: finished

        def walk(i, path):
            if state.get(i) == 1:
                out.append("the nodes " + " -> ".join(path[path.index(i):] + [i]) + " depend on each other in a circle")
            if i in state:
                return
            state[i] = 1
            for d in by_id[i].get("depends") or []:
                walk(d, path + [i])
            state[i] = 2
        for i in by_id:
            walk(i, [])
    return out


def load_plan(path):
    try:
        plan = json.loads(read(path))
    except OSError as e:
        raise Refusal("plan_invalid", f"cannot read the plan file {path}: {e.strerror}")
    except ValueError as e:
        raise Refusal("plan_invalid", f"{path} is not valid JSON ({e}). Correct the file and run the command again")
    problems = plan_problems(plan)
    if problems:
        raise Refusal("plan_invalid", f"{path} has {len(problems)} problem(s):\n  - " + "\n  - ".join(problems)
                      + "\nCorrect the file and run the command again")
    return plan


# ------------------------------------------------------------------ the task

class Task:
    def __init__(self, folder):
        self.dir = folder
        self.state = json.loads(read(os.path.join(folder, "state.json")))
        self.plan, self.root = self.state["plan"], self.state["root"]
        self.nodes = {n["id"]: n for n in self.plan["nodes"]}

    def save(self):
        write(os.path.join(self.dir, "state.json"), json.dumps(self.state, indent=1))

    def of(self, i):
        return self.state["nodes"][i]

    def path(self, kind, i):
        return os.path.join(self.dir, kind, f"{i}.md")

    def blocked(self):
        """{id: the node it cannot run without} for every pending node behind a given-up node."""
        out = {}
        changed = True
        while changed:  # a node may depend on one that comes later in the list: repeat until nothing changes
            changed = False
            for i, n in self.nodes.items():
                if i in out or self.of(i)["state"] != "pending":
                    continue
                cause = next((d for d in n.get("depends") or [] if self.of(d)["state"] == "given_up" or d in out), None)
                if cause is not None:
                    out[i], changed = cause, True
        return out

    def deliverable(self):
        """(name, path, characters in it now) of the file the finished work hands over, or None."""
        name = self.plan.get("deliverable")
        if not name:
            return None
        path = os.path.join(self.root, name)
        return name, path, os.path.getsize(path) if os.path.isfile(path) else 0

    def response(self, i):
        """The sections of a node's response; none when the file is gone."""
        try:
            return sections(read(self.path("responses", i)))
        except OSError:
            return {}

    def followups(self):
        """(undecided, added, parked). A follow-up is added when a node names it under `from` and that node is done
        or can still be done: one that failed, was given up or waits for such a node takes nothing up."""
        blocked = self.blocked()
        named = {f for i, n in self.nodes.items() if self.of(i)["state"] in ("done", "pending", "running")
                 and i not in blocked for f in n.get("from") or []}
        out = ([], [], [])
        for f in self.state.get("followups", []):
            out[1 if f["id"] in named else 2 if f.get("parked") else 0].append(f)
        return out

    def threshold(self):
        return min(STOP, START + len(self.followups()[1]) // EVERY)

    def ready(self):
        blocked = self.blocked()
        return [i for i in self.nodes if self.of(i)["state"] == "pending" and i not in blocked
                and all(self.of(d)["state"] == "done" for d in self.nodes[i].get("depends") or [])]


def lock(folder):
    """One command at a time per task: sub-agents call `done` at the same moment, and each reads and writes state.json.
    ponytail: one lock for the whole task, held while a check runs, so checks run one after another. If checks have
    to run side by side, hold the lock only around reading and writing the state."""
    path, mine = os.path.join(folder, "lock"), str(os.getpid())
    end = time.monotonic() + CHECK_TIMEOUT_S + 60
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, mine.encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if os.name == "posix":
                    os.kill(int(read(path) or 0), 0)  # raises when the command that held the lock is gone
            except (ProcessLookupError, ValueError):
                try:
                    os.remove(path)
                except OSError:
                    pass
                continue
            except OSError:
                pass
            if time.monotonic() > end:
                raise Refusal("busy", f"another command has held this task for a long time. If none is running, delete {path}")
            time.sleep(0.2)

    def unlock():
        try:
            if read(path) == mine:
                os.remove(path)
        except OSError:
            pass
    atexit.register(unlock)


def find_task(given):
    task = find_folder(given)
    lock(task)
    return Task(task)


def find_folder(given):
    if given:
        folder = os.path.abspath(given)
        if not os.path.isfile(os.path.join(folder, "state.json")):
            raise Refusal("no_task", f"{folder} is not a task folder (it has no state.json). `start` prints the folder")
        return folder
    home = os.path.join(os.getcwd(), ".atomic-decompose")
    found = sorted(os.path.join(home, d) for d in (os.listdir(home) if os.path.isdir(home) else [])
                   if os.path.isfile(os.path.join(home, d, "state.json")))
    if len(found) != 1:
        raise Refusal("no_task", (f"there is no task under {home}: run `start`, or give --task <folder>" if not found else
                                  "there are several tasks here; give one with --task:\n  " + "\n  ".join(found)))
    return found[0]


def check_log(task, i, attempt):
    return os.path.join(task.dir, "logs", f"{i}-{attempt}.log")


NAMES = "|".join(HEADINGS).replace("Follow up", "Follow[ -]?ups?")
HEADING = re.compile(r"\s*(?:#{1,6}\s*)?(?:\d+[.)]\s*)?(?:\*\*|__)?(%s)\s*:?\s*(?:\*\*|__)?\s*:?[\s#]*$" % NAMES, re.I)
# `Needs: none` on one line, for the headings that may say none
INLINE = re.compile(r"\s*(?:#{1,6}\s*)?(?:\*\*|__)?(%s)\s*(?:\*\*|__)?\s*:\s*(?:\*\*|__)?\s*(\S.*)$" % NAMES.split("|", 2)[2], re.I)


def sections(text):
    """{heading in lower case: body} of a response file. A heading is `## Result`; `**Result**` and `Result:` on
    a line of their own are taken too, since models write them, and so is `Needs: none` on one line."""
    out, name = {}, None
    for line in text.splitlines():
        m = HEADING.match(line)
        if not m:
            m = INLINE.match(line)
            m = m if m and NOTHING.match(m.group(2)) else None
        key = m and ("follow up" if m.group(1).lower().startswith("follow") else m.group(1).lower())
        if m and key not in out:  # the first one counts: `Result:` inside the evidence is text, not a new Result
            name = key
            out[name] = (m.group(2) + "\n") if m.re is INLINE else ""
        elif name:
            out[name] += line + "\n"
    return {k: v.strip() for k, v in out.items()}


def items(text):
    """The follow-ups of a `Follow up` section, one per bullet or line. A line that says none, a code fence and
    what is in it are left out; an indented line without a bullet belongs to the line before it."""
    out, fenced = [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        if fenced or not line.strip():
            continue
        t, n = BULLET.subn("", line)
        t = t.strip()
        if not t or NONE_LINE.match(t):
            continue
        if out and not n and line[:1] in " \t":
            out[-1] += " " + t
        else:
            out.append(t)
    return out


BULLET = re.compile(r"^\s*(?:[-*+\u2022]|\d+[.)])\s+")
NONE_LINE = re.compile(r"\W*(?:(?:none|nothing|n/a)\b.{0,40}|no(?:\s+(?:follow|further|more|other)\b.{0,40})?)\W*$", re.I)


def says_nothing(text):
    return all(NONE_LINE.match(BULLET.sub("", line).strip()) for line in text.splitlines() if line.strip())


def follow_line(f):
    return f"{f['id']} (node {f['node']}): {first_line(f['text'], 300)}"


def first_line(text, most=140):
    line = " ".join((text.strip().splitlines() or [""])[0].split())
    return line if len(line) <= most else line[:most - 3] + "..."


def brief(task, i):
    n, s = task.nodes[i], task.of(i)
    order = list(task.nodes)
    lines = [f"# Node {i}: {n['title']}", "",
             f"Node {order.index(i) + 1} of {len(order)}, try {s['tries'] + 1} of {TRIES}. The whole task answers: "
             f"{task.plan['question']}", "", "## Goal", "", n["goal"], ""]
    if task.plan.get("context"):
        lines += ["## About the whole job", "", task.plan["context"], ""]
    if n.get("assumes"):
        lines += ["## This task assumes", ""] + [f"{k}. {a}" for k, a in enumerate(n["assumes"], 1)] + [""]
    if n.get("files"):
        lines += ["## Files you may change", ""] + [f"- {f}" for f in n["files"]]
        lines += [f"- {task.deliverable()[0]} (your part of it, as a draft)"] if task.deliverable() else []
        lines.append("")
    if n.get("depends"):
        lines += ["## Results this builds on (read what you need)", ""]
        for d in n["depends"]:
            path = task.path("responses", d)
            size = f"{os.path.getsize(path)} characters" if os.path.isfile(path) else "not written"
            lines.append(f"- {path} ({size}): node {d}, {task.nodes[d]['title']}")
        lines.append("")
    if task.deliverable():
        lines += ["## The deliverable", "", f"`{task.deliverable()[0]}` is finished last, when `next` prints `report`, from "
                  "every result. This node may put its part into it as a draft; it does not finish it.", ""]
    if n.get("skill"):
        lines += ["## Skill to follow", "", f"Read the skill `{n['skill']}` first and do this task its way.", ""]
    lines += ["## Check", ""]
    if n.get("check_cmd"):
        lines += [f"`done` runs this in {task.root} and the node is finished when it exits 0 "
                  f"(time limit {CHECK_TIMEOUT_S} s):", "", f"    {n['check_cmd']}", ""]
    else:
        lines += ["The result is judged by these points; say under Evidence where each one can be seen:", ""]
        lines += [f"- {p}" for p in n["check"]] + [""]
    lines += ["## When the work is done", "", f"Write {task.path('responses', i)} with exactly these five headings:", "",
              "    ## Result", f"    The answer, or what was made. At most {RESULT_MAX} characters; detail goes in files.",
              "    ## Evidence", "    Where it can be seen: files, commands you ran, sources.",
              "    ## Not as expected", "    Each thing that contradicted this brief or surprised you, or the word none.",
              "    ## Needs", "    Information you could not get, or the word none.",
              "    ## Follow up", "    What this result shows is worth looking into or doing and no node of the plan covers: a name, "
              "event, cause or part that came up and was not followed. One per line, each readable alone. Or the word none.", "",
              "Then run:", "", f"    {ad(task.dir, 'done', i)}", ""]
    if s.get("sub"):
        lines += ["That ends your work. Say in a sentence what `done` printed and stop: run no other command of that "
                  "script, and do no other node.", ""]
    return "\n".join(lines)


def report(task):
    blocked = task.blocked()
    lines = [f"# Report: {task.plan['question']}", "", "## Results", ""]
    flagged, unfinished = [], []
    for i, n in task.nodes.items():
        s = task.of(i)
        if s["state"] == "done":
            got = task.response(i)
            lines += [f"### {i} {n['title']}", "", got.get("result", ""), ""]
            flagged += [f"- node {i}, {h.lower()}: {got[h.lower()]}" for h in REPORTS
                        if not NOTHING.match(got.get(h.lower(), "none"))]  # all of it, looked at or not
        elif s["state"] == "given_up":
            unfinished.append(f"- {i} {n['title']}: given up after {s['tries']} failed checks "
                              f"(log: {check_log(task, i, s['tries'])})")
        else:
            unfinished.append(f"- {i} {n['title']}: not done, because it needs node {blocked.get(i, '?')}")
    lines += ["## Not finished", ""] + (unfinished or ["Nothing."]) + [""]
    lines += ["## Reported by nodes", ""] + (flagged or ["Nothing."]) + [""]
    undecided, _, parked = task.followups()
    lines += ["## Follow-ups that were not taken up", ""] + ([
        f"- {follow_line(f)} [parked, score {f['parked']['score']}: {f['parked']['why']}]" for f in parked]
        + [f"- {follow_line(f)} [not decided]" for f in undecided] or ["None."]) + [""]
    changed = task.state.get("checks_changed") or []
    lines += ["## Checks that were changed during the run", ""] + ([f"- node {i}" for i in changed] or ["None."]) + [""]
    return "\n".join(lines)


# ------------------------------------------------------------------ checks

def run_check(command, cwd, log_path, timeout):
    """Exit code of one shell command, or None when it ran past `timeout` (its whole process group is killed)."""
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    with open(log_path, "wb") as out:
        kw = ({"start_new_session": True} if os.name == "posix"
              else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP})
        p = subprocess.Popen(command, shell=True, cwd=cwd, stdout=out, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, **kw)
        try:
            return p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                os.killpg(p.pid, signal.SIGKILL)
            else:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            p.wait()
            return None


def tail(path):
    """The last lines of a log, and of those at most TAIL_CHARS characters: one line can be megabytes."""
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - 16 * TAIL_CHARS))
            text = "".join(f.read().decode("utf-8", "replace").splitlines(keepends=True)[-TAIL_LINES:]).rstrip()
    except OSError:
        return ""
    return text if len(text) <= TAIL_CHARS else f"[cut to the last {TAIL_CHARS} characters]\n" + text[-TAIL_CHARS:]


# ------------------------------------------------------------------ the commands

def cmd_start(a):
    root = os.path.abspath(a.root)
    if not os.path.isdir(root):
        raise Refusal("usage", f"--root {root} is not a folder: give the folder the work is done in")
    plan = load_plan(a.plan)
    if any(n.get("from") for n in plan["nodes"]):
        raise Refusal("plan_invalid", "`from` names a follow-up a node reported, and a new task has none: leave it out")
    home, name, n = os.path.join(root, ".atomic-decompose"), a.name or time.strftime("%Y%m%d-%H%M%S"), 1
    while not a.name and os.path.exists(os.path.join(home, name)):  # two tasks started in the same second
        n += 1
        name = f"{time.strftime('%Y%m%d-%H%M%S')}-{n}"
    folder = os.path.join(home, name)
    if os.path.exists(folder):
        raise Refusal("task_exists", f"{folder} exists already. To carry on with it run `status`; "
                                     "for a second task give another --name")
    state = {"version": VERSION, "root": root, "created": now(), "plan": plan,
             "nodes": {n["id"]: {"state": "pending", "tries": 0} for n in plan["nodes"]}}
    write(os.path.join(folder, "plan.json"), json.dumps(plan, indent=1))
    write(os.path.join(folder, "state.json"), json.dumps(state, indent=1))
    os.makedirs(os.path.join(folder, "responses"))  # so that a shell redirect into it works
    log(folder, "started", nodes=len(plan["nodes"]))
    note = ""
    if not plan.get("deliverable"):
        note = ("\nThe plan names no `deliverable`. If the job asks for one file at the end (a report, a document), add "
                f"\"deliverable\": \"<path>\" to {os.path.join(folder, 'plan.json')} and run `plan`.")
    print(f"STARTED {folder}\n{len(plan['nodes'])} nodes. To change the plan later, edit {os.path.join(folder, 'plan.json')} "
          f"and run `plan`.{note}\nNow run:\n    {ad(folder, 'next')}")


def delegate(task, many):
    """Hands out ready nodes until `many` are out, each for one sub-agent. False when there is none to hand out
    and none out. Two nodes that name the same file are not out at the same time."""
    out = [i for i in task.nodes if task.of(i)["state"] == "running"]
    before = list(out)
    taken = {f for i in out for f in task.nodes[i].get("files") or []}
    for i in task.ready():
        files = set(task.nodes[i].get("files") or [])
        if len(out) >= many:
            break
        if files & taken:
            continue
        taken |= files
        out.append(i)
    if not out:
        return False
    for i in out:
        if i not in before:
            task.of(i).update(state="running", handed_at=now())
            log(task.dir, "node_handed", node=i, tries=task.of(i)["tries"], sub=True)
        task.of(i)["sub"] = True
        write(task.path("briefs", i), brief(task, i))
    task.save()
    lines = [f"ACTION delegate ({len(out)} node" + ("s)" if len(out) > 1 else ")"), "",
             "Give each node below to a sub-agent of its own" + (", all at once where your harness allows" if len(out) > 1 else "")
             + ". Tell a sub-agent only this, with the file of its node:", "",
             "    Read the file <brief> and do exactly what it says.", ""]
    lines += [f"  {i:<4} {task.nodes[i]['title']}" + (" (handed out before and not finished)" if i in before else "")
              + f"\n       brief: {task.path('briefs', i)}" for i in out]
    lines += ["", "A sub-agent knows nothing but its brief, and it runs `done` for its node itself. Do not do these nodes "
              "yourself. When every sub-agent has come back, run `status` to read what they found, then:", "",
              f"    {ad(task.dir, 'next', '--many', str(many))}"]
    print("\n".join(lines))
    return True


def cmd_next(a):
    task = find_task(a.task)
    running = [i for i in task.nodes if task.of(i)["state"] == "running"]
    failed = [i for i in task.nodes if task.of(i)["state"] == "failed"]
    if a.many and not failed:
        if a.many < 1:
            raise Refusal("usage", "--many takes the number of sub-agents to use at once, 1 or more")
        delegate(task, a.many) or review(task) or final_report(task)
    elif running:
        i = running[0]
        if task.of(i).pop("sub", None):
            task.save()
        print(f"ACTION do {i} (handed out before and not finished: carry on with it)\n")
        print(brief(task, i))
    elif failed:
        i = failed[0]
        s = task.of(i)
        print(f"ACTION reassess {i}\n\nNode {i} ({task.nodes[i]['title']}) failed its check {s['tries']} times. Do not try it "
              f"a third time as it is. Its last log: {check_log(task, i, s['tries'])}\n\n"
              f"Edit {os.path.join(task.dir, 'plan.json')} to do one of these, then run `plan`:\n"
              f"- split it: replace node {i} by smaller nodes, each with its own check (give them new ids, and point "
              "the nodes that depended on it at the new ones);\n"
              "- correct it: change its goal, or its check if the check itself is wrong (that is recorded and reported);\n"
              "- remove it, and take it out of every `depends`.\n\n"
              f"    {ad(task.dir, 'plan')}\n\nOr give it up, so that it and the nodes that need it are reported as not done:\n\n"
              f"    {ad(task.dir, 'plan', '--stands')}")
    else:
        ready = task.ready()
        if ready:
            i = ready[0]
            task.of(i).update(state="running", handed_at=now())
            write(task.path("briefs", i), brief(task, i))
            task.save()
            log(task.dir, "node_handed", node=i, tries=task.of(i)["tries"])
            print(f"ACTION do {i}\n")
            print(brief(task, i))
        else:
            review(task) or final_report(task)


def review(task):
    """Before the report the whole result is held against the question. True when the review was printed: it is
    asked while a node's report is unanswered, and otherwise REVIEWS times at most. `plan` answers it."""
    st = task.state
    reported = [i for i in task.nodes if task.of(i).get("reported")]
    undecided = task.followups()[0]
    if not (st.get("review_open") or reported or undecided or (not st.get("reviewed") and st.get("reviews", 0) < REVIEWS)):
        return False
    if not st.get("review_open"):
        st.update(review_open=True, reviews=st.get("reviews", 0) + 1)
        task.save()
        log(task.dir, "review", round=st["reviews"], reported=reported)
    blocked, last = task.blocked(), st["reviews"] >= REVIEWS
    lines = [f"ACTION review ({st['reviews']}" + (f" of {REVIEWS})" if st["reviews"] <= REVIEWS else ")"), "",
             "No node is left, and that is not yet the end. Judge the whole result against the question, not node by node:",
             "", f"    {task.plan['question']}", ""]
    d = task.deliverable()
    if d:
        lines += [f"`{d[0]}` " + (f"has {d[2]} bytes now. That is a draft" if d[2] else "is not written yet")
                  + ": it is finished after this review, when `next` prints `report`, and what this review adds has to "
                  "reach it. Do not end the task here.", ""]
    lines += ["1. Hold the result against what the job was given: its tests, gate, specification or the request itself, "
             "not the checks you wrote. If that can be run, run it now and read what fails.",
             "2. Read what the nodes reported:"]
    for i in reported:
        got = task.response(i)
        lines += [f"   - node {i}, {h.lower()}: {first_line(got.get(h.lower(), ''), 300)}" for h in REPORTS
                  if task.of(i)["reported"].get(h)]
    lines += [] if reported else ["   - nothing."]
    open_nodes = [f"   - {i} {task.nodes[i]['title']}" for i in task.nodes if task.of(i)["state"] != "done" or i in blocked]
    lines += ["3. Nodes that were not finished:"] + (open_nodes or ["   - none."])
    if undecided:
        t = task.threshold()
        lines += ["4. Follow-ups that nodes reported and nobody has decided:"] + [f"   - {follow_line(f)}" for f in undecided]
        lines += [f"   Decide every one; the plan cannot stand before that. Score how much the answer to the question "
                  f"needs it, from 1 to 10: {ANCHORS}.",
                  f"   - {t} or more: add a new node for it to plan.json with \"from\": [\"{undecided[0]['id']}\"], small, "
                  f"with a check, and run `plan`. A node takes up {FROM_MAX} follow-ups at most.",
                  f"   - less than {t}: set it aside with your score and your reason:",
                  f"         {park_form(task, undecided[0]['id'])}"]
    lines.append("")
    lines += ["If something is missing, wrong or unfinished" + (
        f": the whole has been reviewed {st['reviews']} times, so add nodes only for what is broken, what a node reported "
        "or a follow-up, and say the rest in the report." if last else " and can still be done: the work goes on.")
        + f" Add a node for each such part to {os.path.join(task.dir, 'plan.json')}, small, with a check that fails now, "
        "and run", "", f"    {ad(task.dir, 'plan')}", ""]
    lines += ["When every follow-up above is decided, run", "", f"    {ad(task.dir, 'next')}"] if undecided else [
        "If the result answers the question in full, or nothing more can be done, say so:", "",
        f"    {ad(task.dir, 'plan', '--stands')}"]
    print("\n".join(lines))
    return True


def park_form(task, i):
    """The park command with its score and reason left open: it cannot be run as printed."""
    return ad(task.dir, "park", i).replace(" --task", ' --score N --why "<why the answer does not need it>" --task')


def final_report(task):
    text = report(task)
    write(os.path.join(task.dir, "report.md"), text)
    log(task.dir, "report")
    d = task.deliverable()
    print("ACTION report\n")
    if d:
        stamp = [d[2], os.path.getmtime(d[1]) if d[2] else 0]
        seen = task.state.setdefault("deliverable_at_report", stamp)
        task.save()
        if seen != stamp:
            print(f"`{d[0]}` was written after the report was first printed. If it holds every result below, the task "
                  "is FINISHED.\n")
        else:
            print(f"Last step: write the final `{d[0]}` now ({d[1]}). "
                  + (f"The draft in it has {d[2]} bytes: go through every result below and the response files behind "
                     "them, and put in what the draft lacks." if d[2] else
                     "It is not written yet: write it from every result below and the response files behind them.")
                  + " The task is not finished until that file is.\n")
    print("No node is left to do. Give the user the answer to the question from the results below, "
          "and say plainly what is under `Not finished`, `Reported by nodes` and `Follow-ups that were not taken up`. If something is still missing, "
          f"add nodes to {os.path.join(task.dir, 'plan.json')} and run `plan`.\n")
    print(text)


def cmd_done(a):
    task = find_task(a.task)
    i = a.id
    if i not in task.nodes:
        raise Refusal("not_ready", f"there is no node {i!r}. The nodes are: {', '.join(task.nodes)}")
    s, n = task.of(i), task.nodes[i]
    if s["state"] != "running":
        raise Refusal("not_ready", f"node {i} is {s['state'].replace('_', ' ')}, not handed out. Run `next`:\n    {ad(task.dir, 'next')}")
    path = task.path("responses", i)
    form = "\n".join(f"## {h}" for h in HEADINGS)
    if not os.path.isfile(path):
        raise Refusal("response_invalid", f"write {path} first, with these five headings and text under each:\n{form}")
    got = sections(read(path))
    missing = [h for h in HEADINGS if not got.get(h.lower())]
    if missing:
        raise Refusal("response_invalid", f"{path} has no text under: {', '.join(missing)}. It needs these five headings, "
                                          f"each with text (the word none under the last three if there is nothing):\n{form}")
    if not items(got["follow up"]) and not says_nothing(got["follow up"]):
        raise Refusal("response_invalid", f"under `Follow up` in {path} there is no follow-up and not the word none. "
                                          "Write one follow-up per line, or none")
    if len(got["result"]) > RESULT_MAX:
        raise Refusal("response_invalid", f"the Result in {path} has {len(got['result'])} characters; the most is "
                                          f"{RESULT_MAX}. Say the outcome there, put the detail in a file and name it under Evidence")
    if n.get("check_cmd"):
        limit = float(os.environ.get("AD_CHECK_TIMEOUT_S") or CHECK_TIMEOUT_S)
        log_path = check_log(task, i, s["tries"] + 1)
        code = run_check(n["check_cmd"], task.root, log_path, limit)
        if code != 0:
            s["tries"] += 1
            how = f"ran past {limit:g} s and was stopped" if code is None else f"exited {code}"
            last = s["tries"] >= TRIES
            if last:
                s["state"] = "failed"
            task.save()
            log(task.dir, "node_failed" if last else "check_failed", node=i, tries=s["tries"], exit=code)
            then = ((f"that was try {s['tries']} of {TRIES}: the node cannot be finished as it is. Say so to whoever gave you "
                     "this node, with the reason, and stop" if s.get("sub") else
                     f"that was try {s['tries']} of {TRIES}: the plan has to change for this node. Run\n    {ad(task.dir, 'next')}")
                    if last else f"that was try {s['tries']} of {TRIES}: correct the work and run `done {i}` again")
            raise Refusal("check_failed", f"node {i}: the check {how}.\n    {n['check_cmd']}\n--- the end of {log_path}\n"
                                          f"{tail(log_path)}\n---\nnext: {then}", 1)
    reported = {h: True for h in REPORTS if not NOTHING.match(got[h.lower()])}
    s.update(state="done", done_at=now(), reported=reported)
    known = task.state.setdefault("followups", [])
    new = [{"id": f"F{len(known) + k}", "node": i, "text": t} for k, t in enumerate(items(got["follow up"]), 1)]
    known += new
    task.save()
    log(task.dir, "node_done", node=i, tries=s["tries"], reported=sorted(reported), followups=[f["id"] for f in new])
    count = sum(1 for k in task.nodes if task.of(k)["state"] == "done")
    print(f"DONE {i} ({count} of {len(task.nodes)} nodes done)")
    if n.get("check"):
        print("Its check points were taken on your word: " + " | ".join(n["check"]))
    if s.get("sub"):
        print("This node is finished, and so is your work: say that it is done and stop. Run no other command of this script.")
        return
    if reported:
        print(f"This response reports something under {' and '.join(reported)}. Decide now whether the plan must change. "
              f"If it must, edit {os.path.join(task.dir, 'plan.json')} and run `plan`; if the plan holds, go on.")
    if new:
        print(f"{len(new)} follow-up(s) recorded ({', '.join(f['id'] for f in new)}). The review looks at them.")
    if not task.ready() and not any(task.of(k)["state"] in ("running", "failed") for k in task.nodes):
        d = task.deliverable()
        print("No node is left and the task is not over: the review comes now, and the task ends when `next` prints `report`"
              + (f", which is when `{d[0]}` is finished." if d else "."))
    print(f"Now run:\n    {ad(task.dir, 'next')}")


def cmd_status(a):
    task = find_task(a.task)
    blocked = task.blocked()
    count = {}
    for i in task.nodes:
        state = "blocked" if i in blocked else task.of(i)["state"]
        count[state] = count.get(state, 0) + 1
    print(f"TASK {task.dir}\nQuestion: {task.plan['question']}\n{len(task.nodes)} nodes: "
          + ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in count.items()))
    notes = []
    for i, n in task.nodes.items():
        s = task.of(i)
        state, more = ("blocked" if i in blocked else s["state"]), ""
        if state == "done":
            got = task.response(i)
            more = " - " + first_line(got.get("result", ""))
            notes += [f"  node {i}, {h.lower()}: {first_line(got.get(h.lower(), ''), 300)}" for h in REPORTS
                      if s.get("reported", {}).get(h)]
        elif state == "running":
            more = f" (handed out {s.get('handed_at')}, try {s['tries'] + 1} of {TRIES})"
        elif state == "blocked":
            more = f" (needs node {blocked[i]}, which was given up)"
        elif n.get("depends"):
            more = f" (after {', '.join(n['depends'])})"
        print(f"  {i:<4} {state.replace('_', ' '):<8} {n['title']}{more}")
    if notes:
        print("Reported by nodes; decide whether the plan must change (`plan`), or say it holds (`plan --stands`):")
        print("\n".join(notes))
    undecided = task.followups()[0]
    if undecided:
        print(f"{len(undecided)} follow-up(s) not decided; the review asks for them:")
        print("\n".join(f"  {follow_line(f)}" for f in undecided))
    print(f"Each result is in {os.path.join(task.dir, 'responses')}{os.sep}<id>.md. Now run:\n    {ad(task.dir, 'next')}")


def cmd_plan(a):
    task = find_task(a.task)
    lines = []
    if a.stands:
        try:
            edited = json.loads(read(os.path.join(task.dir, "plan.json")))
            plan_problems(edited)
        except (OSError, ValueError):
            edited = None
        if edited != task.plan:
            raise Refusal("plan_edited", "plan.json is not the plan in force: it was edited. Run `plan` to apply it, or put "
                                         f"it back and run `plan --stands` again:\n    {ad(task.dir, 'plan')}")
    undecided = task.followups()[0]
    if a.stands and task.state.get("review_open") and undecided:
        raise Refusal("undecided", f"{len(undecided)} follow-up(s) are not decided, so the plan cannot stand yet:\n  "
                      + "\n  ".join(follow_line(f) for f in undecided) + f"\nScore each ({ANCHORS}). At {task.threshold()} or "
                      f"more add a new node with \"from\": [\"<id>\"] and run `plan`; below that run, with your score "
                      f"and reason\n    " + park_form(task, undecided[0]["id"]))
    if a.stands:
        for i in task.nodes:
            if task.of(i)["state"] == "failed":
                task.of(i)["state"] = "given_up"
                lines.append(f"node {i} is given up")
    else:
        new = load_plan(os.path.join(task.dir, "plan.json"))
        fresh = {n["id"]: n for n in new["nodes"]}
        known = {f["id"] for f in task.state.get("followups", [])}
        wrong = sorted({f for n in new["nodes"] for f in n.get("from") or []} - known)
        if wrong:
            raise Refusal("plan_invalid", f"`from` names {', '.join(wrong)}, which is no follow-up of this task. "
                                          f"The follow-ups are: {', '.join(sorted(known)) or 'none'}")
        kept = {}
        for i, old in task.nodes.items():
            s = task.of(i)
            if i not in fresh:
                if s["state"] == "done":
                    raise Refusal("plan_invalid", f"node {i} is done and cannot be removed: put it back in plan.json. "
                                                  "Its result stays; add a new node for work that has to be done again")
                lines.append(f"node {i} removed")
            elif fresh[i] == old:
                kept[i] = s
            elif set(fresh[i].get("from") or []) - set(old.get("from") or []):
                raise Refusal("plan_invalid", f"node {i} was in the plan before; it cannot take a follow-up up. Take `from` "
                                              "out of it and add a new node for the follow-up")
            elif s["state"] == "done":
                if any((fresh[i].get(k) or None) != (old.get(k) or None) for k in ("goal", "check_cmd", "check", "from")):
                    raise Refusal("plan_invalid", f"node {i} is done; its goal, check and `from` cannot change. Put them back, "
                                                  "and add a new node for work that has to be done again")
                kept[i] = s
                lines.append(f"node {i}: its description was changed; its result stays")
            else:
                kept[i] = {"state": "pending", "tries": 0}
                lines.append(f"node {i} changed and will be handed out again")
                if any(fresh[i].get(k) != old.get(k) for k in ("check_cmd", "check")):
                    task.state.setdefault("checks_changed", []).append(i)
                    lines.append(f"node {i}: its check was changed; the report will say so")
        for i in fresh:
            if i not in task.nodes:
                kept[i] = {"state": "pending", "tries": 0}
                lines.append(f"node {i} added")
        if new.get("deliverable") != task.plan.get("deliverable"):
            lines.append(f"the deliverable is {new.get('deliverable') or 'none'}")
        if not lines:
            print("plan.json is the plan already in force; nothing was changed. If the plan holds as it is, run "
                  f"`plan --stands`:\n    {ad(task.dir, 'plan', '--stands')}")
            return
        task.state["plan"], task.state["nodes"] = new, {i: kept[i] for i in fresh}
        task.state.pop("deliverable_at_report", None)
    for s in task.state["nodes"].values():
        s.pop("reported", None)  # the plan was looked at: what nodes reported is dealt with
    task.state.update(reviewed=bool(a.stands and task.state.get("review_open")), review_open=False)
    task.save()
    log(task.dir, "plan_stands" if a.stands else "plan_changed", changes=lines)
    print("\n".join(["PLAN " + ("stands" if a.stands else "changed")] + lines + [f"Now run:\n    {ad(task.dir, 'next')}"]))


def cmd_park(a):
    task = find_task(a.task)
    known = {f["id"]: f for f in task.state.get("followups", [])}
    added, t = {f["id"] for f in task.followups()[1]}, task.threshold()
    a.ids = list(dict.fromkeys(a.ids))
    for i in a.ids:
        if i not in known:
            raise Refusal("usage", f"there is no follow-up {i!r}. The follow-ups are: {', '.join(known) or 'none'}")
        if i in added:
            raise Refusal("usage", f"follow-up {i} is covered by a node of the plan and cannot be parked")
    if not 1 <= a.score <= 10 or len(a.why.strip()) < WHY_MIN or "<" in a.why:
        raise Refusal("usage", f"give --score from 1 to 10 and under --why your reason in a sentence ({WHY_MIN} "
                               "characters or more): why the answer does not need this")
    if a.score >= t:
        raise Refusal("score_high", f"a score of {a.score} is at or above the threshold of {t} ({ANCHORS}): the answer needs "
                                    f"this. Add a node for it to {os.path.join(task.dir, 'plan.json')} with "
                                    f"\"from\": [\"{a.ids[0]}\"] and run `plan`")
    for i in a.ids:
        known[i]["parked"] = {"score": a.score, "why": a.why.strip(), "at": now()}
    task.save()
    log(task.dir, "parked", followups=a.ids, score=a.score)
    left = task.followups()[0]
    print(f"PARKED {', '.join(a.ids)} (score {a.score}); the report will list them. {len(left)} follow-up(s) left to decide.")
    if not left and task.state.get("review_open"):
        print(f"Every follow-up is decided. If the plan in plan.json changed, apply it:\n    {ad(task.dir, 'plan')}\n"
              f"If the result answers the question in full, say so:\n    {ad(task.dir, 'plan', '--stands')}")
    else:
        print(f"Now run:\n    {ad(task.dir, 'next')}")


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("start", help="check the plan and create the task")
    s.add_argument("--root", required=True, help="the folder the work is done in; checks run there")
    s.add_argument("--plan", required=True, help="the plan file (JSON)")
    s.add_argument("--name", help="a name for the task folder (default: the date and time)")
    s.set_defaults(fn=cmd_start)
    for name, fn, text in (("next", cmd_next, "what to do now"), ("done", cmd_done, "finish a node"),
                           ("status", cmd_status, "where things stand"), ("plan", cmd_plan, "apply the edited plan.json")):
        s = sub.add_parser(name, help=text)
        if name == "done":
            s.add_argument("id", help="the node, as `next` named it")
        if name == "plan":
            s.add_argument("--stands", action="store_true", help="the plan holds as it is; failed nodes are given up")
        if name == "next":
            s.add_argument("--many", type=int, default=0, metavar="N",
                           help="for sub-agents: hand out up to N nodes at once, each to be given to one sub-agent")
        s.add_argument("--task", help="the task folder `start` printed (default: the one task under ./.atomic-decompose/)")
        s.set_defaults(fn=fn)
    s = sub.add_parser("park", help="set follow-ups aside that the answer does not need")
    s.add_argument("ids", nargs="+", metavar="id", help="follow-ups, as the review named them (F1 F2 ...)")
    s.add_argument("--score", type=int, required=True, help="how much the answer needs them, 1 to 10")
    s.add_argument("--why", required=True, help="the reason, in a sentence")
    s.add_argument("--task", help="the task folder `start` printed (default: the one task under ./.atomic-decompose/)")
    s.set_defaults(fn=cmd_park)
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except Refusal as e:
        print(f"ERROR [{e.code}] {e}", file=sys.stderr)
        return e.exit_code
    return 0


if __name__ == "__main__":
    sys.exit(main())
