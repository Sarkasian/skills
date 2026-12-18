#!/usr/bin/env python3
"""atomic-decompose: keeps a plan on disk as a tree of small checked nodes, hands them out and takes their results.

  decompose.py start --root <workspace> --plan <file>   check the plan and create the task
  decompose.py next   [--task <folder>]                 what to do now: one action, with all it needs
  decompose.py next --many N                            the same for sub-agents: up to N nodes at once, each for one sub-agent
  decompose.py done <id> [--task <folder>]              take a node's response, run its check, record the result
  decompose.py status [--task <folder>]                 where things stand; the command to run after a context refresh
  decompose.py plan [--stands] [--task <folder>]        apply the edited plan.json, or say the plan holds as it is
  decompose.py score F1=7 F2=3 --why <text>             say how much the answer needs each follow-up, 1 to 10

Without --task, the one task under ./.atomic-decompose/ is used.

The plan is a tree. A node is `do` (atomic: done and checked), `split` (its parts are written when the results
it waits for are in) or `ask` (a question to the user). The nodes with one parent are a tranche: together they
answer the parent, and the top tranche answers the question. `next` prints one of these actions:

  challenge    a new tranche: what is missing from this split, and what overlaps?
  do           an atomic node, with its brief
  split        a split node whose results are in: write its parts
  reassess     a node reported something, or failed its check twice: judge whether the plan changes
  synthesise   every part of a node is finished: decide the follow-ups, answer the node from its parts
  ask, wait    a question for the user; and the point where everything left depends on an answer
  report       the question is answered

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

VERSION = "0.10.0"
CHECK_TIMEOUT_S = 600
TRIES = 2          # checks a node may fail before the plan has to change
TOP = "top"        # the id of the question itself: the parent of every node that names no parent
KINDS = ("do", "split", "ask")
# A follow-up joins the plan when its necessity score reaches the threshold, and is parked below it. The threshold
# rises one step per EVERY follow-ups taken up, from START to STOP; `start --necessity` and `--raise-every` set them.
# ponytail: the settled design (DESIGN.md section 6) also steps it per hour of working time and scores the first
# plan. Neither is built: add them when a run shows a plan that grows without end, or a first plan padded to avoid
# the score.
START, STOP, EVERY = 5, 8, 5
FROM_MAX = 3     # follow-ups one hand-written node may take up, so that one node cannot clear the list
WHY_MIN = 15     # characters of the reason for a score
ANCHORS = ("10 the request names it, or cannot be answered without it; 8 a check stated in the request cannot pass "
           "without it; 5 the answer is better with it (it adds a fact, a cause or a part the answer lacks); "
           "2 pleasant to have")
RESULT_MAX = 1500  # characters of a response's Result; the detail belongs in files
TAIL_LINES, TAIL_CHARS = 30, 4000
HEADINGS = ("Result", "Evidence", "Not as expected", "Needs", "Follow up")
REPORTS = HEADINGS[2:4]  # what a node reports and the coordinator has to judge before the work goes on
NODE_KEYS = ("id", "title", "kind", "goal", "parent", "assumes", "depends", "files", "check_cmd", "check", "skill", "from")
PLAN_KEYS = ("question", "deliverable", "context", "methods", "nodes")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*$")
NOTHING = re.compile(r"\W*(none|nothing|no|n/a)\W*$", re.I)
FORM = "\n".join(f"## {h}" for h in HEADINGS)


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


def as_id(value):
    return str(value) if isinstance(value, int) and not isinstance(value, bool) else value


def plan_problems(plan):
    """Every reason the plan cannot be run, each with what to write instead. Ids are made strings in place."""
    if not isinstance(plan, dict):
        return ['the plan is not a JSON object: write {"question": "...", "nodes": [...]}']
    out = [f"unknown key `{k}` at the top (known: {', '.join(PLAN_KEYS)})" for k in plan if k not in PLAN_KEYS]
    if "context" in plan and not (isinstance(plan["context"], str) and plan["context"].strip()):
        out.append("`context` must be text: what every node has to know about the job (tools, limits, where things are)")
    if "methods" in plan and not strings(plan["methods"]):
        out.append("`methods` must be a list of the skills (name or path) that say how this kind of work is done")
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
        return out + ["`nodes` is missing or empty: a list of objects, one per node"]
    seen = set()
    for n in nodes:
        n.update({k: as_id(n[k]) for k in ("id", "parent") if k in n})
        if isinstance(n.get("depends"), list):
            n["depends"] = [as_id(d) for d in n["depends"]]
        i = n.get("id")
        if not (isinstance(i, str) and ID.match(i)) or i == TOP:
            out.append(f"a node has the id {i!r}: use a short string of letters, digits, `.`, `-` or `_`, like \"1\" "
                       f"(`{TOP}` is the question itself)")
            continue
        if i in seen:
            out.append(f"node {i}: the id is used twice")
        seen.add(i)
        out += [f"node {i}: unknown key `{k}` (known: {', '.join(NODE_KEYS)})" for k in n if k not in NODE_KEYS]
        kind = n.get("kind", "do")
        if kind not in KINDS:
            out.append(f"node {i}: kind `{kind}` is not known. A node is `do` (atomic, with a check), `split` (its parts "
                       "are written later, when the results it depends on are in) or `ask` (a question to the user)")
        for key in ("title", "goal"):
            if not (isinstance(n.get(key), str) and n[key].strip()):
                out.append(f"node {i}: `{key}` is missing" + (
                    ": for a split node, the question its parts will answer together" if key == "goal" and kind == "split"
                    else ": the question to put to the user" if key == "goal" and kind == "ask" else ""))
        for key in ("assumes", "depends", "files", "from"):
            if key in n and not (strings(n[key]) or n[key] == []):
                out.append(f"node {i}: `{key}` must be a list of strings")
        if strings(n.get("from")) and len(n["from"]) > FROM_MAX:
            out.append(f"node {i}: `from` names {len(n['from'])} follow-ups; a node takes up {FROM_MAX} at most. "
                       "Give each piece of work its own node")
        if "skill" in n and not (isinstance(n["skill"], str) and n["skill"].strip()):
            out.append(f"node {i}: `skill` must be the name or path of a skill")
        if "parent" in n and not isinstance(n["parent"], str):
            out.append(f"node {i}: `parent` must be the id of the split node it is a part of; leave it out at the top")
        cmd, points = n.get("check_cmd"), n.get("check")
        if kind == "ask" and (cmd is not None or points is not None or n.get("from")):
            out.append(f"node {i}: an `ask` node has no check and no `from`: the user's answer is its result")
        elif kind == "do" and (cmd is None) == (points is None):
            out.append(f"node {i}: give exactly one of `check_cmd` (a command that fails while the work is missing "
                       "or wrong) and `check` (a list of points the result is judged by)")
        elif cmd is not None and points is not None:
            out.append(f"node {i}: give `check_cmd` or `check`, not both")
        elif cmd is not None and not (isinstance(cmd, str) and cmd.strip()):
            out.append(f"node {i}: `check_cmd` must be one command as a string")
        elif points is not None and not strings(points):
            out.append(f"node {i}: `check` must be a list of points, each a sentence")
    by_id = {n["id"]: n for n in nodes if isinstance(n.get("id"), str)}
    for i, n in by_id.items():
        p = n.get("parent")
        if isinstance(p, str):
            if p == i or p not in by_id:
                out.append(f"node {i}: its parent {p!r} is " + ("itself" if p == i else "not a node of the plan"))
            elif by_id[p].get("kind", "do") != "split":
                out.append(f"node {i}: its parent {p} is a `{by_id[p].get('kind', 'do')}` node. Only a `split` node has "
                           f"parts: set \"kind\": \"split\" on node {p}")
        for d in n["depends"] if strings(n.get("depends")) else []:
            if d == i or d not in by_id:
                out.append(f"node {i}: depends on {d!r}, which is " + ("itself" if d == i else "not a node of the plan"))
            elif (by_id[d].get("parent") or TOP) != (n.get("parent") or TOP):
                out.append(f"node {i}: depends on {d}, which has another parent. `depends` names nodes of the same "
                           "tranche; what a node needs from elsewhere comes through its parent, so put the dependency there")
    if not out:
        for key, word in (("depends", "depend on each other"), ("parent", "are each other's parents")):
            state = {}  # 1: being walked, 2: finished

            def walk(i, path):
                if state.get(i) == 1:
                    out.append("the nodes " + " -> ".join(path[path.index(i):] + [i]) + f" {word} in a circle")
                if i in state:
                    return
                state[i] = 1
                for d in (by_id[i].get(key) or []) if key == "depends" else [by_id[i][key]] if by_id[i].get(key) else []:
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

    def kind(self, i):
        return "split" if i == TOP else self.nodes[i].get("kind", "do")

    def parent(self, i):
        return self.nodes[i].get("parent") or TOP

    def kids(self, p):
        """The tranche of p: the nodes that together answer it, in the order of the plan."""
        return [i for i in self.nodes if self.parent(i) == p]

    def name(self, i):
        return "the question" if i == TOP else f"node {i} ({self.nodes[i]['title']})"

    def goal(self, i):
        return self.plan["question"] if i == TOP else self.nodes[i]["goal"]

    def above(self, i):
        """The ancestors of a node, nearest first, without the top."""
        out = []
        while i != TOP and self.parent(i) != TOP:
            i = self.parent(i)
            out.append(i)
        return out

    def blocked(self):
        """{id: the node it cannot run without} for every open node behind a given-up node, or inside a blocked one."""
        out = {}
        changed = True
        while changed:  # a node may depend on one that comes later in the list: repeat until nothing changes
            changed = False
            for i, n in self.nodes.items():
                if i in out or self.of(i)["state"] not in ("pending", "asked"):
                    continue
                cause = next((d for d in n.get("depends") or [] if self.of(d)["state"] == "given_up" or d in out), None)
                if cause is None and self.parent(i) in out:
                    cause = out[self.parent(i)]
                if cause is not None:
                    out[i], changed = cause, True
        return out

    def settled(self, i, blocked):
        """Nothing more will happen to this node as the plan is: it is done, given up, or cannot run."""
        return self.of(i)["state"] in ("done", "given_up") or i in blocked

    def deliverable(self):
        """(name, path, bytes in it now, when it was last written) of the file the work hands over, or None."""
        name = self.plan.get("deliverable")
        if not name:
            return None
        path = os.path.join(self.root, name)
        there = os.path.isfile(path)
        return name, path, os.path.getsize(path) if there else 0, os.path.getmtime(path) if there else 0

    def response(self, i):
        """The sections of a node's response; none when the file is gone."""
        try:
            return sections(read(self.path("responses", i)))
        except OSError:
            return {}

    def followups(self, tranche=None):
        """(undecided, taken, parked), of one tranche or of all. A follow-up is taken when a node names it under
        `from` and that node is done or can still be done: one that failed, was given up or waits for such a
        node takes nothing up."""
        blocked = self.blocked()
        named = {f for i, n in self.nodes.items() if self.of(i)["state"] in ("done", "pending", "running")
                 and i not in blocked for f in n.get("from") or []}
        out = ([], [], [])
        for f in self.state.get("followups", []):
            if tranche in (None, self.tranche_of(f)):
                out[1 if f["id"] in named else 2 if f.get("parked") else 0].append(f)
        return out

    def tranche_of(self, f):
        """The parent whose tranche a follow-up belongs to: that of the node that reported it."""
        return self.parent(f["node"]) if f["node"] in self.nodes else TOP

    def threshold(self):
        start, stop, every = self.state.get("necessity") or (START, STOP, EVERY)
        return min(stop, start + len(self.followups()[1]) // every)

    def reopen(self, i):
        """A node that was pulled together and now has an open part again is open again, and so is all above it."""
        out = []
        while True:
            s = self.of(i)
            if s["state"] == "running":  # it was being pulled together: that starts again, with the new part
                s["state"] = "pending"
            elif s["state"] == "done":
                s.update(state="pending", tries=0)
                out.append(f"{self.name(i)} is open again: a part of it is not finished")
            if i == TOP:
                return out
            i = self.parent(i)

    def agenda(self):
        """Everything that can be done now as (action, id), in the order of the tree: depth first, so that one
        part is carried to its end before the next is opened."""
        blocked, out = self.blocked(), []

        def tranche(p):
            kids = self.kids(p)
            if p not in self.state["challenged"] and all(self.of(k)["state"] == "pending" for k in kids):
                out.append(("challenge", p))
                return
            for k in kids:
                n, state = self.nodes[k], self.of(k)["state"]
                if state not in ("pending", "running") or k in blocked or any(
                        self.of(d)["state"] != "done" for d in n.get("depends") or []):
                    continue
                if self.kind(k) != "split":
                    out.append((self.kind(k), k))
                elif not self.kids(k):
                    out.append(("split", k))
                else:
                    tranche(k)
            if self.of(p)["state"] != "done" and all(self.settled(k, blocked) for k in kids):
                out.append(("synthesise", p))
        tranche(TOP)
        return out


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


def response_form(task, i, result):
    return [f"Write {task.path('responses', i)} with exactly these five headings:", "",
            "    ## Result", f"    {result} At most {RESULT_MAX} characters; detail goes in files.",
            "    ## Evidence", "    Where it can be seen: files, commands you ran, sources.",
            "    ## Not as expected", "    Each thing that contradicted this brief or surprised you, or the word none.",
            "    ## Needs", "    Information you could not get, or the word none.",
            "    ## Follow up", "    What this result shows is worth looking into or doing and no node of the plan covers: a name, "
            "event, cause or part that came up and was not followed. One per line, each readable alone. Or the word none.", ""]


def brief(task, i):
    n, s = task.nodes[i], task.of(i)
    order = list(task.nodes)
    lines = [f"# Node {i}: {n['title']}", "",
             f"Node {order.index(i) + 1} of {len(order)}, try {s['tries'] + 1} of {TRIES}. The whole task answers: "
             f"{task.plan['question']}", ""]
    if task.above(i):
        lines += ["It is a part of:"] + [f"- node {a}, {task.nodes[a]['title']}: {first_line(task.nodes[a]['goal'], 200)}"
                                         for a in task.above(i)] + [""]
    lines += ["## Goal", "", n["goal"], ""]
    if s.get("broken"):
        lines += ["## Its check passed before and fails now", "", "A later node changed something this one rests on. Repair "
                  f"it so that this check and the later work both hold. The log: {check_log(task, i, 'again')}", ""]
    if task.plan.get("context"):
        lines += ["## About the whole job", "", task.plan["context"], ""]
    if n.get("assumes"):
        lines += ["## This task assumes", ""] + [f"{k}. {a}" for k, a in enumerate(n["assumes"], 1)] + [""]
    if n.get("files"):
        lines += ["## Files you may change", ""] + [f"- {f}" for f in n["files"]]
        lines += [f"- {task.deliverable()[0]} (your part of it, as a draft)"] if task.deliverable() else []
        lines.append("")
    if n.get("depends"):
        lines += ["## Results this builds on (read what you need)", ""] + [result_line(task, d) for d in n["depends"]] + [""]
    if task.deliverable():
        lines += ["## The deliverable", "", f"`{task.deliverable()[0]}` is finished last, when the whole is pulled together, "
                  "from every result. This node may put its part into it as a draft; it does not finish it.", ""]
    if n.get("skill"):
        lines += ["## Skill to follow", "", f"Read the skill `{n['skill']}` first and do this task its way.", ""]
    lines += ["## Check", ""]
    if n.get("check_cmd"):
        lines += [f"`done` runs this in {task.root} and the node is finished when it exits 0 "
                  f"(time limit {CHECK_TIMEOUT_S} s):", "", f"    {n['check_cmd']}", ""]
    else:
        lines += ["The result is judged by these points; say under Evidence where each one can be seen:", ""]
        lines += [f"- {p}" for p in n["check"]] + [""]
    lines += ["## When the work is done", ""] + response_form(task, i, "The answer, or what was made.")
    lines += ["Then run:", "", f"    {ad(task.dir, 'done', i)}", ""]
    if s.get("sub"):
        lines += ["That ends your work. Say in a sentence what `done` printed and stop: run no other command of that "
                  "script, and do no other node.", ""]
    return "\n".join(lines)


def result_line(task, i):
    path = task.path("responses", i)
    size = f"{os.path.getsize(path)} characters" if os.path.isfile(path) else "not written"
    return f"- {path} ({size}): node {i}, {task.nodes[i]['title']}"


def report(task):
    blocked = task.blocked()
    lines = [f"# Report: {task.plan['question']}", ""]
    if task.of(TOP)["state"] == "done":
        lines += ["## Answer", "", task.response(TOP).get("result", ""), ""]
    lines += ["## Results", ""]
    flagged, unfinished, asked = [], [], []

    def walk(p, depth):
        for i in task.kids(p):
            n, s = task.nodes[i], task.of(i)
            if s["state"] == "done":
                got = task.response(i)
                text = got.get("result", "") if task.kind(i) != "ask" else read(task.path("responses", i)).strip()
                lines.extend([f"{'#' * min(6, 3 + depth)} {i} {n['title']}", "", text, ""])
                flagged.extend(f"- node {i}, {h.lower()}: {got[h.lower()]}" for h in REPORTS
                               if not NOTHING.match(got.get(h.lower(), "none")))  # all of it, judged or not
            elif s["state"] == "given_up":
                unfinished.append(f"- {i} {n['title']}: given up after {s['tries']} failed checks "
                                  f"(log: {check_log(task, i, s['tries'])})")
            elif task.kind(i) == "ask" and i not in blocked:
                asked.append(f"- {i} {n['title']}: {n['goal']}")
            elif i in blocked:
                unfinished.append(f"- {i} {n['title']}: not done, because it needs node {blocked[i]}")
            else:
                unfinished.append(f"- {i} {n['title']}: not done yet")
            walk(i, depth + 1)
    walk(TOP, 0)
    got = task.response(TOP) if task.of(TOP)["state"] == "done" else {}
    flagged += [f"- the whole, {h.lower()}: {got[h.lower()]}" for h in REPORTS if not NOTHING.match(got.get(h.lower(), "none"))]
    lines += ["## Not finished", ""] + (unfinished or ["Nothing."]) + [""]
    lines += ["## Questions to the user without an answer", ""] + (asked or ["None."]) + [""]
    lines += ["## Reported by nodes", ""] + (flagged or ["Nothing."]) + [""]
    undecided, _, parked = task.followups()
    parked = sorted(parked, key=lambda f: -f["parked"]["score"])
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
    try:
        first, last = (int(x) for x in (a.necessity or f"{START}:{STOP}").split(":"))
        if not (1 <= first <= last <= 10 and a.raise_every >= 1):
            raise ValueError
    except ValueError:
        raise Refusal("usage", "--necessity takes START:STOP, two scores from 1 to 10 like 5:8, and --raise-every a "
                               "number of follow-ups, 1 or more")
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
    state = {"version": VERSION, "root": root, "created": now(), "plan": plan, "challenged": [], "challenge": None,
             "necessity": [first, last, a.raise_every],
             "nodes": {i: {"state": "pending", "tries": 0} for i in [TOP] + [n["id"] for n in plan["nodes"]]}}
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


def methods(task):
    m = task.plan.get("methods")
    return [f"The method for this kind of work is in the skill(s) {', '.join(m)}: read them first if they are not in "
            "your context now.", ""] if m else []


def plan_path(task):
    return os.path.join(task.dir, "plan.json")


def once(task, i, event, **more):
    """Logs an action the first time it is printed for a node, not every time `next` is asked again."""
    seen = task.state.setdefault("printed", [])
    if [event, i] not in seen:
        seen.append([event, i])
        task.save()
        log(task.dir, event, node=i, **more)


def challenge(task, p):
    task.state["challenge"] = p
    once(task, p, "challenge")
    task.save()
    top = p == TOP
    lines = [f"ACTION challenge {p}", "", "This split is new and nobody has questioned it yet. "
             + ("The question" if top else f"Node {p} ({task.nodes[p]['title']})") + ":", "", f"    {task.goal(p)}", "",
             "is to be answered by these parts together:"]
    lines += [f"  {k:<5} [{task.kind(k)}] {task.nodes[k]['title']}: {first_line(task.nodes[k]['goal'], 160)}" for k in task.kids(p)]
    lines += ["", "One pass, one question: what is missing from this split, and what overlaps? Hold it against "
              + ("the request as it was given, line by line" if top else "the node's question and the results it rests on")
              + ", not against what is easy to do. A part nobody can know yet is not missing: it is a `split` node.", ""]
    lines += methods(task)
    lines += [f"- Something is missing or overlaps: correct {plan_path(task)}"
              + ("" if top else f" (a new part carries \"parent\": \"{p}\")") + ", then run", "",
              f"    {ad(task.dir, 'plan')}", "", "- The split holds: run", "", f"    {ad(task.dir, 'plan', '--stands')}"]
    print("\n".join(lines))


def split(task, i):
    once(task, i, "split")
    n = task.nodes[i]
    lines = [f"ACTION split {i}", "", f"Node {i} ({n['title']}) is not atomic yet. Its question:", "", f"    {n['goal']}", ""]
    if task.above(i):
        lines += ["It is a part of: " + "; ".join(f"node {x} ({task.nodes[x]['title']})" for x in task.above(i)), ""]
    if n.get("depends"):
        lines += ["The results it waited for are in. Read them first:"] + [result_line(task, d) for d in n["depends"]] + [""]
    lines += methods(task)
    lines += [f"Now write its parts into {plan_path(task)}, each a new node with \"parent\": \"{i}\":",
              "- The parts do not overlap, and together they answer the node's question: nothing is missing.",
              "- Take the parts from what the results say, not from memory.",
              "- A part you can do in one sitting is a `do` node, with a goal that can be read alone and a check. A part "
              "whose own parts depend on what is still to be found is a `split` node: a goal, and `depends` on the node "
              "that finds it out.",
              "- `depends` names parts of this node only.", "", "Then run", "", f"    {ad(task.dir, 'plan')}"]
    print("\n".join(lines))


def reassess_failed(task, i):
    s, n = task.of(i), task.nodes[i]
    once(task, i, "reassess", why="failed")
    print(f"ACTION reassess {i}\n\nNode {i} ({n['title']}) failed its check {s['tries']} times. Do not try it "
          f"a third time as it is. Its last log: {check_log(task, i, s['tries'])}\n\n"
          f"Edit {plan_path(task)} to do one of these, then run `plan`:\n"
          f"- split it: set \"kind\": \"split\" on node {i} and add smaller nodes with \"parent\": \"{i}\", each with "
          "its own check;\n"
          "- correct it: change its goal, or its check if the check itself is wrong (that is recorded and reported);\n"
          "- ask: if it was split before and its parts fail in the same way, add a node of kind `ask` with the "
          "question for the user;\n"
          "- remove it, and take it out of every `depends`.\n\n"
          f"    {ad(task.dir, 'plan')}\n\nOr give it up, so that it and the nodes that need it are reported as not done:\n\n"
          f"    {ad(task.dir, 'plan', '--stands')}")


def reassess(task, reported, undecided):
    """What nodes reported, and the follow-ups they named, are judged when they come in and before any other
    node is done: the node is the jury, the coordinator the judge."""
    ids = [i for i in task.nodes if i in reported or any(f["node"] == i for f in undecided)]
    once(task, " ".join(ids), "reassess", why="reported")
    lines = [f"ACTION reassess {' '.join(ids)}", "", "Results came in that you have to judge before the work goes on. "
             "The nodes only report; you decide what it means for the plan.", ""]
    if undecided:
        t = task.threshold()
        lines += ["Follow-ups: what a result showed is worth looking into or doing, and no node covers."]
        lines += [f"  - {follow_line(f)}" for f in undecided]
        lines += [f"Score how much the answer to the whole question needs each, from 1 to 10: {ANCHORS}.",
                  "One command for all of them:", "", f"    {score_form(task, [f['id'] for f in undecided])}", "",
                  f"At {t} or more the script adds a node for the follow-up, beside the node that reported it, and that part of the "
                  f"plan is not pulled together before it is done. Below {t} it is parked, and the report offers it to the user. Score what the answer needs, "
                  "not what ends the task sooner.", ""]
    if reported:
        lines += ["Reported as not as expected or as needed:"]
        for i in reported:
            got = task.response(i)
            lines += [f"  - node {i}, {h.lower()}: {first_line(got.get(h.lower(), ''), 400)}" for h in REPORTS
                      if task.of(i)["reported"].get(h)]
            lines += [f"    the whole response: {task.path('responses', i)}"]
        lines += ["Does this change what is left to do: is a node of the plan now wrong, missing or no longer needed?", "",
                  f"- It does: edit {plan_path(task)} (add nodes, change or remove nodes that are not done; what only the "
                  "user can supply is a node of kind `ask`), then run", "", f"    {ad(task.dir, 'plan')}", "",
                  "- The plan holds as it is: run", "", f"    {ad(task.dir, 'plan', '--stands')}"]
    print("\n".join(lines))


def score_form(task, ids):
    """The score command with its scores and reason left open: it cannot be run as printed."""
    return ad(task.dir, "score", *[f"{i}=N" for i in ids]).replace(" --task", ' --why "<your reason>" --task')


def synthesise(task, p):
    s, top = task.of(p), p == TOP
    if s["state"] != "running":
        s.update(state="running", handed_at=now(), handed_ts=time.time())
        task.save()
        log(task.dir, "synthesise", node=p)
    kids = task.kids(p)
    lines = [f"ACTION synthesise {p}", "", "Every part of " + task.name(p) + " is finished. Pull them together now. "
             + ("The question" if top else "Its question") + ":", "", f"    {task.goal(p)}", "",
             "The parts and their results. Read the files; do not work from memory:"]
    lines += [result_line(task, k) for k in kids if task.of(k)["state"] == "done"]
    lines += [f"- not finished: node {k}, {task.nodes[k]['title']}" for k in kids if task.of(k)["state"] != "done"]
    lines.append("")
    step = 1
    undecided = task.followups(p)[0]
    if undecided:
        t = task.threshold()
        lines += [f"{step}. Decide these follow-ups first; `done` is refused while one is open. Score how much the answer "
                  f"to the whole question needs each, from 1 to 10: {ANCHORS}."]
        lines += [f"   - {follow_line(f)}" for f in undecided]
        lines += ["   One command for all of them:", "", f"       {score_form(task, [f['id'] for f in undecided])}", "",
                  f"   At {t} or more the script adds a node for the follow-up and the work goes on. Below {t} it is parked, "
                  "and the report offers it to the user. Score what the answer needs, not what ends the task sooner.", ""]
        step += 1
    lines += [f"{step}. Answer the question above from these results. If they do not answer it in full (a part is missing, "
              "two results disagree, a result opens something the answer needs), the work goes on: add nodes to "
              f"{plan_path(task)}" + ("" if top else f" with \"parent\": \"{p}\"") + " and run", "",
              f"       {ad(task.dir, 'plan')}", ""]
    d, form = task.deliverable() if top else None, response_form(task, p, "The answer to the question above, from the parts.")
    last = ""
    if d:
        last = (f"this is the last step of the task. Write the final `{d[0]}` now ({d[1]}): go through every result file "
                + (f"and put in what the draft of {d[2]} bytes lacks" if d[2] else "and put it together from them")
                + ". Then ")
    lines += [f"{step + 1}. Otherwise {last}write the answer down. {form[0]}"] + form[1:]
    lines += ["Then run:", "", f"    {ad(task.dir, 'done', p)}"]
    print("\n".join(lines))


def do(task, i):
    s = task.of(i)
    again = s["state"] == "running"
    if again:
        s.pop("sub", None)
    else:
        s.update(state="running", handed_at=now())
        log(task.dir, "node_handed", node=i, tries=s["tries"])
    write(task.path("briefs", i), brief(task, i))
    task.save()
    print(f"ACTION do {i}" + (" (handed out before and not finished: carry on with it)" if again else "") + "\n")
    print(brief(task, i))


def ask(task, i):
    task.of(i).update(state="asked", asked_at=now())
    task.save()
    log(task.dir, "asked", node=i)
    print("\n".join([f"ACTION ask {i}", "", "Only the user can answer this. Put the question to the user now, in your reply "
                     "or with your harness's question tool:", "", f"    {task.nodes[i]['goal']}", "",
                     f"- When the user has answered: write the answer, in the user's words, to {task.path('responses', i)} "
                     "and run", "", f"    {ad(task.dir, 'done', i)}", "",
                     "- Until then the work that does not need the answer goes on: run", "", f"    {ad(task.dir, 'next')}", "",
                     "Do not answer it yourself, and assume nothing in the user's place."]))


def wait(task):
    blocked = task.blocked()
    asked = [i for i in task.nodes if task.of(i)["state"] == "asked" and i not in blocked]
    if not asked:
        print(f"Nothing can be done as the plan is. Run `status` to see why, change {plan_path(task)} and run `plan`:\n"
              f"    {ad(task.dir, 'status')}")
        return
    log(task.dir, "wait", nodes=asked)
    lines = ["ACTION wait", "", "Everything that is left needs an answer from the user. End your turn now with these "
             "questions and with the report so far, below:", ""]
    lines += [f"  node {i}: {task.nodes[i]['goal']}\n      the answer goes to {task.path('responses', i)}, then "
              f"`{ad(task.dir, 'done', i)}`" for i in asked]
    print("\n".join(lines + ["", report(task)]))


def delegate(task, many, items):
    """Hands out ready `do` nodes until `many` are out, each for one sub-agent. False when the coordinator has
    something to do first, or there is none to hand out. Two nodes that name the same file are not out together."""
    out = [i for i in task.nodes if task.of(i)["state"] == "running" and task.kind(i) == "do"]
    before = list(out)
    if not out and (not items or items[0][0] != "do"):
        return False
    taken = {f for i in out for f in task.nodes[i].get("files") or []}
    for kind, i in items:
        files = set(task.nodes[i].get("files") or []) if kind == "do" else None
        if len(out) >= many:
            break
        if kind != "do" or i in out or files & taken:
            continue
        taken |= files
        out.append(i)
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
              "yourself. When every sub-agent has come back, run", "", f"    {ad(task.dir, 'next', '--many', str(many))}"]
    print("\n".join(lines))
    return True


def cmd_next(a):
    task = find_task(a.task)
    if a.many < 0:
        raise Refusal("usage", "--many takes the number of sub-agents to use at once, 1 or more")
    failed = [i for i in task.nodes if task.of(i)["state"] == "failed"]
    if failed:
        return reassess_failed(task, failed[0])
    reported = [i for i in task.nodes if task.of(i).get("reported")]
    undecided = [f for f in task.followups()[0] if f["node"] != TOP]  # what the whole leaves open is the user's to take up
    if reported or undecided:
        return reassess(task, reported, undecided)
    items = task.agenda()
    if a.many and delegate(task, a.many, items):
        return
    if not items:
        return final_report(task) if task.of(TOP)["state"] == "done" else wait(task)
    kind, i = items[0]
    {"challenge": challenge, "split": split, "do": do, "ask": ask, "synthesise": synthesise}[kind](task, i)


def final_report(task):
    text = report(task)
    write(os.path.join(task.dir, "report.md"), text)
    log(task.dir, "report")
    d = task.deliverable()
    print("ACTION report\n\nThe question is answered and the task is FINISHED. Give the user the answer below"
          + (f" and `{d[0]}`" if d else "") + ", and say plainly what is under `Not finished`, `Questions to the user "
          "without an answer` and `Reported by nodes`. Offer the user the follow-ups that were not taken up: if the user "
          f"wants one, score it again with 10 (`score`), or add nodes to {plan_path(task)} and run `plan`; the task then "
          "goes on.\n")
    print(text)


def response_of(task, i):
    """The sections of a node's response file, or a refusal that says what it lacks."""
    path = task.path("responses", i)
    if not os.path.isfile(path):
        raise Refusal("response_invalid", f"write {path} first, with these five headings and text under each:\n{FORM}")
    got = sections(read(path))
    missing = [h for h in HEADINGS if not got.get(h.lower())]
    if missing:
        raise Refusal("response_invalid", f"{path} has no text under: {', '.join(missing)}. It needs these five headings, "
                                          f"each with text (the word none under the last three if there is nothing):\n{FORM}")
    if not items(got["follow up"]) and not says_nothing(got["follow up"]):
        raise Refusal("response_invalid", f"under `Follow up` in {path} there is no follow-up and not the word none. "
                                          "Write one follow-up per line, or none")
    if len(got["result"]) > RESULT_MAX:
        raise Refusal("response_invalid", f"the Result in {path} has {len(got['result'])} characters; the most is "
                                          f"{RESULT_MAX}. Say the outcome there, put the detail in a file and name it under Evidence")
    return got


def cmd_done(a):
    task = find_task(a.task)
    i = a.id
    if i != TOP and i not in task.nodes:
        raise Refusal("not_ready", f"there is no node {i!r}. The nodes are: {', '.join(task.nodes)}")
    s, kind = task.of(i), task.kind(i)
    n = {} if i == TOP else task.nodes[i]
    run_next = f"Run `next`:\n    {ad(task.dir, 'next')}"
    if kind == "ask":
        path = task.path("responses", i)
        if s["state"] != "asked":
            raise Refusal("not_ready", f"node {i} is a question to the user, and it is {s['state'].replace('_', ' ')}, not asked. {run_next}")
        if not (os.path.isfile(path) and read(path).strip()):
            raise Refusal("response_invalid", f"write the user's answer to {path} first. If the user has not answered, the "
                                              f"other work goes on. {run_next}")
        s.update(state="done", done_at=now())
        task.save()
        log(task.dir, "answered", node=i)
        print(f"DONE {i}: the user's answer is recorded.\nNow run:\n    {ad(task.dir, 'next')}")
        return
    if s["state"] != "running":
        raise Refusal("not_ready", f"{task.name(i)} is {s['state'].replace('_', ' ')}, not handed out. {run_next}")
    limit = float(os.environ.get("AD_CHECK_TIMEOUT_S") or CHECK_TIMEOUT_S)
    if kind == "split":
        blocked = task.blocked()
        unfinished = [k for k in task.kids(i) if not task.settled(k, blocked)]
        if unfinished:
            raise Refusal("not_ready", f"{task.name(i)} cannot be pulled together yet: its part(s) {', '.join(unfinished)} "
                                       f"are not finished. {run_next}")
        undecided = task.followups(i)[0]
        if undecided:
            raise Refusal("undecided", f"{len(undecided)} follow-up(s) of its parts are not decided:\n  "
                          + "\n  ".join(follow_line(f) for f in undecided) + f"\nScore each from 1 to 10 ({ANCHORS}):\n    "
                          + score_form(task, [f["id"] for f in undecided]))
    got = response_of(task, i)
    if kind == "split":
        # A later node must not break an earlier one: the checks of the parts run once more, now that all are done.
        broken = []
        for k in task.kids(i):
            if task.of(k)["state"] == "done" and task.nodes[k].get("check_cmd") and run_check(
                    task.nodes[k]["check_cmd"], task.root, check_log(task, k, "again"), limit) != 0:
                task.of(k).update(state="pending", tries=0, broken=True)
                broken.append(k)
        if broken:
            task.save()
            log(task.dir, "node_broken", nodes=broken, at=i)
            raise Refusal("check_failed", f"the check of node(s) {', '.join(broken)} passed before and fails now: a later "
                                          f"node broke it. They are handed out again for repair. {run_next}", 1)
        d = task.deliverable() if i == TOP else None
        if d and (not d[2] or d[3] < s.get("handed_ts", 0) - 1):
            raise Refusal("deliverable", f"`{d[0]}` " + ("is not written" if not d[2] else "has not been touched since the "
                          "parts were finished") + f". Write the final file now ({d[1]}) from every result, then run "
                          f"`done {TOP}` again")
    if n.get("check_cmd"):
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
    reported = {} if i == TOP else {h: True for h in REPORTS if not NOTHING.match(got[h.lower()])}
    s.update(state="done", done_at=now(), reported=reported)
    s.pop("broken", None)
    known = task.state.setdefault("followups", [])
    new = [{"id": f"F{len(known) + k}", "node": i, "text": t} for k, t in enumerate(items(got["follow up"]), 1)]
    known += new
    task.save()
    log(task.dir, "node_done", node=i, tries=s["tries"], reported=sorted(reported), followups=[f["id"] for f in new])
    count = sum(1 for k in task.nodes if task.of(k)["state"] == "done")
    print(f"DONE {i} ({count} of {len(task.nodes)} nodes done)")
    if i == TOP:
        return final_report(task)
    if kind == "do" and n.get("check"):
        print("Its check points were taken on your word: " + " | ".join(n["check"]))
    if s.get("sub"):
        print("This node is finished, and so is your work: say that it is done and stop. Run no other command of this script.")
        return
    if reported:
        print(f"This response reports something under {' and '.join(reported)}: `next` asks you to judge it before the "
              "work goes on.")
    if new:
        print(f"{len(new)} follow-up(s) recorded ({', '.join(f['id'] for f in new)}): `next` asks you to score them before "
              "the work goes on.")
    print(f"The task ends when `next` prints `report`. Now run:\n    {ad(task.dir, 'next')}")


def cmd_status(a):
    task = find_task(a.task)
    blocked = task.blocked()
    count, notes, asked = {}, [], []
    lines = []

    def walk(p, depth):
        for i in task.kids(p):
            n, s = task.nodes[i], task.of(i)
            state, more = ("blocked" if i in blocked else s["state"]), ""
            if state == "done":
                more = " - " + first_line(task.response(i).get("result", "") if task.kind(i) != "ask"
                                          else read(task.path("responses", i)))
                got = task.response(i)
                notes.extend(f"  node {i}, {h.lower()}: {first_line(got.get(h.lower(), ''), 300)}" for h in REPORTS
                             if s.get("reported", {}).get(h))
            elif state == "running":
                more = (f" (handed out {s.get('handed_at')}, try {s['tries'] + 1} of {TRIES})" if task.kind(i) != "split"
                        else " (its parts are finished; it is being pulled together)")
            elif state == "blocked":
                more = f" (needs node {blocked[i]}, which was given up)"
            elif state == "asked":
                asked.append(f"  node {i}: {n['goal']}")
            elif task.kind(i) == "split" and not task.kids(i):
                more = " (to be split" + (f" after {', '.join(n['depends'])})" if n.get("depends") else ")")
            elif n.get("depends"):
                more = f" (after {', '.join(n['depends'])})"
            count[state] = count.get(state, 0) + 1
            lines.append(f"  {'  ' * depth}{i:<4} {state.replace('_', ' '):<8} [{task.kind(i)}] {n['title']}{more}")
            walk(i, depth + 1)
    walk(TOP, 0)
    print(f"TASK {task.dir}\nQuestion: {task.plan['question']}\n{len(task.nodes)} nodes: "
          + ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in count.items()))
    print("\n".join(lines))
    if task.plan.get("methods"):
        print("Method skills, to read again after a context refresh: " + ", ".join(task.plan["methods"]))
    if notes:
        print("Reported by nodes and not judged yet; `next` asks for it:")
        print("\n".join(notes))
    if asked:
        print("Questions put to the user and not answered:")
        print("\n".join(asked))
    undecided, taken, parked = task.followups()
    if undecided or taken or parked:
        print(f"Follow-ups: {len(taken)} taken up, {len(parked)} parked, {len(undecided)} not decided. New work joins the "
              f"plan at a score of {task.threshold()} or more.")
        print("\n".join(f"  {follow_line(f)}" for f in undecided))
    print(f"Each result is in {os.path.join(task.dir, 'responses')}{os.sep}<id>.md. Now run:\n    {ad(task.dir, 'next')}")


def plan_in_force(task):
    """True when plan.json is the plan the task runs on: nobody edited it since `plan` was last run."""
    try:
        edited = json.loads(read(plan_path(task)))
        plan_problems(edited)
    except (OSError, ValueError):
        return False
    return edited == task.plan


def cmd_plan(a):
    task = find_task(a.task)
    lines = []
    failed = [i for i in task.nodes if task.of(i)["state"] == "failed"]
    if a.stands:
        if not plan_in_force(task):
            raise Refusal("plan_edited", "plan.json is not the plan in force: it was edited. Run `plan` to apply it, or put "
                                         f"it back and run `plan --stands` again:\n    {ad(task.dir, 'plan')}")
        todo = task.agenda()
        undecided = [f for f in task.followups()[0] if f["node"] != TOP]
        if undecided and not failed:
            raise Refusal("undecided", f"{len(undecided)} follow-up(s) are not decided, so the plan cannot stand yet:\n  "
                          + "\n  ".join(follow_line(f) for f in undecided) + f"\nScore each from 1 to 10 ({ANCHORS}):\n    "
                          + score_form(task, [f["id"] for f in undecided]))
        if not failed and not any(task.of(i).get("reported") for i in task.nodes) and todo and todo[0][0] == "split":
            i = todo[0][1]
            raise Refusal("not_split", f"node {i} is a `split` node and has no parts yet, so the plan cannot stand. Add its "
                                       f"parts to plan.json with \"parent\": \"{i}\" (or, if it is atomic after all, set its kind "
                                       f"to `do` and give it a check), then run\n    {ad(task.dir, 'plan')}")
        for i in failed:
            task.of(i)["state"] = "given_up"
            lines.append(f"node {i} is given up")
    else:
        new = load_plan(plan_path(task))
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
                if any((fresh[i].get(k) or None) != (old.get(k) or None)
                       for k in ("goal", "check_cmd", "check", "from", "kind", "parent")):
                    raise Refusal("plan_invalid", f"node {i} is done; its goal, check, kind, parent and `from` cannot change. "
                                                  "Put them back, and add a new node for work that has to be done again")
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
                lines.append(f"node {i} added" + (f" to node {fresh[i]['parent']}" if fresh[i].get("parent") else ""))
        if new.get("deliverable") != task.plan.get("deliverable"):
            lines.append(f"the deliverable is {new.get('deliverable') or 'none'}")
        if not lines and new == task.plan:
            print("plan.json is the plan already in force; nothing was changed. If the plan holds as it is, run "
                  f"`plan --stands`:\n    {ad(task.dir, 'plan', '--stands')}")
            return
        task.state["plan"], task.state["nodes"] = new, {TOP: task.of(TOP), **{i: kept[i] for i in fresh}}
        task.plan, task.nodes = new, fresh
        blocked = task.blocked()
        for i in fresh:
            if not task.settled(i, blocked):
                lines += task.reopen(task.parent(i))
    for s in task.state["nodes"].values():
        s.pop("reported", None)  # the plan was looked at: what nodes reported is judged
    p = task.state.get("challenge")
    if p is not None and (p == TOP or p in task.nodes):
        task.state["challenged"].append(p)
        lines += [f"the split of {task.name(p)} holds"] if a.stands else []
    task.state["challenge"] = None
    task.state["challenged"] = [p for p in dict.fromkeys(task.state["challenged"]) if p == TOP or p in task.nodes]
    task.save()
    log(task.dir, "plan_stands" if a.stands else "plan_changed", changes=lines)
    print("\n".join(["PLAN " + ("stands" if a.stands else "changed")] + lines + [f"Now run:\n    {ad(task.dir, 'next')}"]))


def cmd_score(a):
    task = find_task(a.task)
    known = {f["id"]: f for f in task.state.get("followups", [])}
    taken = {f["id"] for f in task.followups()[1]}
    scores = {}
    for word in a.scores:
        m = re.match(r"(F\d+)=(\d+)$", word, re.I)
        if not m or not 1 <= int(m.group(2)) <= 10:
            raise Refusal("usage", f"{word!r} is not a score: write each follow-up as its id, `=` and a score from 1 to 10, "
                                   "like F1=7 F2=3")
        i = m.group(1).upper()
        if i not in known:
            raise Refusal("usage", f"there is no follow-up {i!r}. The follow-ups are: {', '.join(known) or 'none'}")
        if i in taken:
            raise Refusal("usage", f"follow-up {i} is taken up by a node of the plan already")
        scores[i] = int(m.group(2))
    if len(a.why.strip()) < WHY_MIN or "<" in a.why:
        raise Refusal("usage", f"give under --why your reason for these scores in a sentence ({WHY_MIN} characters or more)")
    t, lines, added = task.threshold(), [], []
    if any(v >= t for v in scores.values()) and not plan_in_force(task):
        raise Refusal("plan_edited", "plan.json was edited and not applied, and a follow-up that is taken up is written "
                                     f"into it. Apply it first, then score again:\n    {ad(task.dir, 'plan')}")
    for i, v in scores.items():
        f, mark = known[i], {"score": v, "why": a.why.strip(), "at": now()}
        if v < t:
            f["parked"] = mark
            lines.append(f"  {i}: {v}, parked")
            continue
        p, source = task.tranche_of(f), ("the whole" if f["node"] == TOP else f"node {f['node']}")
        node_id = next(x for x in [i] + [f"{i}-{k}" for k in range(2, 99)] if x not in task.nodes)
        task.plan["nodes"].append({
            "id": node_id, "title": first_line(f["text"], 80), **({} if p == TOP else {"parent": p}),
            "goal": f"Follow up what {source} found and left open: {f['text']}\nStart from its result, "
                    f"{task.path('responses', f['node'])}, and find out what the answer to the whole question needs from this.",
            "check": ["says what was found and where it can be seen, or why nothing can be found and what was tried"],
            "from": [i]})
        task.state["nodes"][node_id] = {"state": "pending", "tries": 0}
        task.nodes[node_id] = task.plan["nodes"][-1]
        f.pop("parked", None)
        f["taken"] = {**mark, "node": node_id}
        added.append(p)
        lines.append(f"  {i}: {v}, taken up as node {node_id}")
    for p in dict.fromkeys(added):
        lines += ["  " + line for line in task.reopen(p)]
    if added:
        write(plan_path(task), json.dumps(task.plan, indent=1))
    task.save()
    log(task.dir, "scored", scores=scores, threshold=t, taken=[i for i, v in scores.items() if v >= t])
    left = len(task.followups()[0])
    print("\n".join([f"SCORED against a threshold of {t}"] + lines + [
        f"{left} follow-up(s) of the task are not decided. Now run:\n    {ad(task.dir, 'next')}"]))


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
    s.add_argument("--necessity", metavar="START:STOP", help=f"the score a follow-up needs to join the plan, at the start "
                   f"and at the most (default {START}:{STOP})")
    s.add_argument("--raise-every", type=int, default=EVERY, metavar="N",
                   help=f"the score needed rises by one with every N follow-ups taken up (default {EVERY})")
    s.set_defaults(fn=cmd_start)
    task_help = "the task folder `start` printed (default: the one task under ./.atomic-decompose/)"
    for name, fn, text in (("next", cmd_next, "what to do now"), ("done", cmd_done, "finish a node"),
                           ("status", cmd_status, "where things stand"), ("plan", cmd_plan, "apply the edited plan.json")):
        s = sub.add_parser(name, help=text)
        if name == "done":
            s.add_argument("id", help=f"the node, as `next` named it (`{TOP}` for the whole)")
        if name == "plan":
            s.add_argument("--stands", action="store_true", help="the plan holds as it is; failed nodes are given up")
        if name == "next":
            s.add_argument("--many", type=int, default=0, metavar="N",
                           help="for sub-agents: hand out up to N nodes at once, each to be given to one sub-agent")
        s.add_argument("--task", help=task_help)
        s.set_defaults(fn=fn)
    s = sub.add_parser("score", help="say how much the answer needs each follow-up; the script adds it or parks it")
    s.add_argument("scores", nargs="+", metavar="F1=N", help="a follow-up and its score from 1 to 10")
    s.add_argument("--why", required=True, help="the reason for these scores, in a sentence")
    s.add_argument("--task", help=task_help)
    s.set_defaults(fn=cmd_score)
    a = p.parse_args(argv)
    try:
        a.fn(a)
    except Refusal as e:
        print(f"ERROR [{e.code}] {e}", file=sys.stderr)
        return e.exit_code
    return 0


if __name__ == "__main__":
    sys.exit(main())
