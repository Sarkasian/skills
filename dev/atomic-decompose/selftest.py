#!/usr/bin/env python3
"""Runnable check: `python3 selftest.py` exits 0 when every assertion holds.

Standard library only. Plays whole tasks through `skills/atomic-decompose/scripts/decompose.py` as an agent
would, one process per command, in temporary folders. No model runs.
"""
import atexit
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.normpath(os.path.join(HERE, "..", "..", "skills", "atomic-decompose"))
SCRIPT = os.path.join(SKILL, "scripts", "decompose.py")
TMP = tempfile.mkdtemp(prefix="ad-selftest-")
PY = f'"{sys.executable}"'  # the interpreter running this file: `python3` may be missing (Windows)
_failed = []


@atexit.register
def _cleanup():
    if _failed:
        print(f"the test folders are kept for a look: {TMP}", file=sys.stderr)
    else:
        shutil.rmtree(TMP, ignore_errors=True)  # only the folder mkdtemp made above


def check(ok, what):
    if not ok:
        _failed.append(what)
        print(f"FAIL {what}", file=sys.stderr)


def ad(*args, cwd=None, env=None):
    """(exit code, stdout, stderr) of one command of the script."""
    p = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, encoding="utf-8", cwd=cwd,
                       env={**os.environ, **(env or {})})
    return p.returncode, p.stdout, p.stderr


def refused(code, exit_code, *args, **kw):
    got, out, err = ad(*args, **kw)
    check(got == exit_code and f"ERROR [{code}]" in err, f"`{' '.join(args[:2])}` is refused with [{code}], exit {exit_code}: "
                                                         f"{got} {err[:300]}")
    return err


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def workspace(name):
    """A folder with a small check script: `has.py <file> <word>` exits 0 when the word is in the file."""
    root = os.path.join(TMP, name)
    write(os.path.join(root, "has.py"), "import sys\nsys.exit(0 if sys.argv[2] in open(sys.argv[1]).read() else 'the word is not in the file')\n")
    write(os.path.join(root, "mod.py"), "# start\n")
    return root


def has(word):
    return f"{PY} has.py mod.py {word}"


def node(i, title="Part: a thing", **more):
    more.setdefault("check_cmd", has(f"w{i}")) if "check" not in more else None
    return {"id": i, "title": title, "goal": f"Put w{i} into mod.py.", **more}


def plan_file(root, nodes, name="plan.json", **top):
    path = os.path.join(TMP, "plans", os.path.basename(root) + "-" + name)
    write(path, json.dumps({"question": "Is mod.py complete?", "nodes": nodes, **top}))
    return path


def start(root, nodes, begin=True, **top):
    """A new task. With `begin`, the first split is questioned and holds, as an agent would say."""
    code, out, err = ad("start", "--root", root, "--plan", plan_file(root, nodes, **top))
    check(code == 0 and out.startswith("STARTED "), f"start accepts the plan: {err[:300]}")
    task = out.splitlines()[0].split(" ", 1)[1]
    if begin:
        code, out, _ = ad("next", "--task", task)
        check(action(out) == "ACTION challenge top", f"the first action questions the first split: {out[:80]}")
        ad("plan", "--stands", "--task", task)
    return task


def action(out):
    return " ".join(out.splitlines()[0].split()[:3]) if out else ""


def respond(task, i, result="Done.", unexpected="none", needs="none", follow="none"):
    write(os.path.join(task, "responses", f"{i}.md"),
          f"## Result\n{result}\n## Evidence\nmod.py\n## Not as expected\n{unexpected}\n## Needs\n{needs}\n## Follow up\n{follow}\n")


def add(root, word):
    with open(os.path.join(root, "mod.py"), "a", encoding="utf-8") as f:
        f.write(f"# {word}\n")


def do(root, task, i, word=None, **said):
    """Do node i as an agent would: the work, the response, `done`."""
    add(root, word or "w" + i)
    respond(task, i, **said)
    return ad("done", i, "--task", task)


def change(task, fn):
    """Edit plan.json as an agent would, and apply it."""
    path = os.path.join(task, "plan.json")
    plan = json.load(open(path, encoding="utf-8"))
    fn(plan["nodes"])
    write(path, json.dumps(plan))
    return ad("plan", "--task", task)


def finish(task, i="top", **said):
    """`next` when every part of a node is finished: it is pulled together, and for the top the report follows."""
    code, out, _ = ad("next", "--task", task)
    check(action(out) == f"ACTION synthesise {i}", f"with every part finished, next asks for node {i} to be pulled together: {out[:120]}")
    respond(task, i, **said)
    return ad("done", i, "--task", task)


def tree(root):
    """A hash of every file of the workspace outside the script's own folder."""
    digest = hashlib.sha256()
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d != ".atomic-decompose")  # pruned while walking, so not sorted(os.walk)
        for name in sorted(files):
            with open(os.path.join(folder, name), "rb") as f:
                digest.update(os.path.join(folder, name).encode() + f.read())
    return digest.hexdigest()


# ------------------------------------------------------------------ the plan is checked

def test_plan_problems():
    root = workspace("problems")
    bad = {
        "exactly one of `check_cmd`": [{"id": "1", "title": "t", "goal": "g"}],
        "not both": [node("1", check=["a point"], check_cmd="true", kind="split")],
        "used twice": [node("1"), node("1")],
        "not a node of the plan": [node("1", depends=["9"])],
        "in a circle": [node("1", depends=["2"]), node("2", depends=["1"])],
        "unknown key `chek`": [dict(node("1"), chek="x")],
        "kind `think` is not known": [node("1", kind="think")],
        "`goal` is missing": [{"id": "1", "title": "t", "check_cmd": "true"}],
        "the question its parts will answer": [{"id": "1", "title": "t", "kind": "split"}],
        "`depends` must be a list": [node("1", depends="2")],
        "its parent '9' is not a node": [node("1", parent="9")],
        "Only a `split` node has parts": [node("1"), node("2", parent="1")],
        "which has another parent": [node("1", kind="split"), node("2", parent="1"), node("3", depends=["2"])],
        "an `ask` node has no check": [node("1", kind="ask")],
        "is the question itself": [node("top")],
        "`methods` must be a list": [node("1")],
    }
    for words, nodes in bad.items():
        top = {"methods": "deep-research"} if "methods" in words else {}
        err = refused("plan_invalid", 2, "start", "--root", root, "--plan", plan_file(root, nodes, **top))
        check(words.strip() in err, f"a plan with {words!r} is refused in those words: {err[:300]}")
    err = refused("plan_invalid", 2, "start", "--root", root, "--plan", plan_file(root, [{"id": "1"}, node("2", depends=["3"])]))
    check(err.count("\n  - ") >= 4, f"every problem of a plan is named at once: {err}")
    write(os.path.join(TMP, "plans", "broken.json"), '{"question": ')
    err = refused("plan_invalid", 2, "start", "--root", root, "--plan", os.path.join(TMP, "plans", "broken.json"))
    check("not valid JSON" in err, "a file that is not JSON is named as such")
    refused("usage", 2, "start", "--root", os.path.join(TMP, "nowhere"), "--plan", plan_file(root, [node("1")]))
    refused("usage", 2, "start", "--root", root, "--plan", plan_file(root, [node("1")]), "--necessity", "9:3")
    check(not os.path.exists(os.path.join(root, ".atomic-decompose")), "a refused start leaves nothing behind")
    task = start(root, [{"id": 1, "title": "t", "goal": "g", "check_cmd": has("w1")}, node("2", depends=[1]),
                        {"id": 3, "title": "s", "goal": "g", "kind": "split"}, node("4", parent=3)], begin=False)
    plan = json.load(open(os.path.join(task, "plan.json")))
    check(plan["nodes"][1]["depends"] == ["1"] and plan["nodes"][3]["parent"] == "3", "a number as an id is taken as its string")
    check(os.path.isdir(os.path.join(task, "responses")), "start makes the folder the responses go in")
    refused("task_exists", 2, "start", "--root", root, "--plan", plan_file(root, [node("1")]), "--name", os.path.basename(task))


# ------------------------------------------------------------------ a flat plan runs to its report

def test_a_flat_plan_runs_to_the_report():
    root = workspace("flat")
    task = start(root, [node("1", files=["mod.py"], assumes=["mod.py exists"]),
                        node("2", "Part: reading", check=["names the word"], skill="reading-skill"),
                        node("3", depends=["1", "2"])], begin=False, methods=["method-skill"])
    before = tree(root)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION challenge top" and "what is missing from this split, and what overlaps?" in out
          and "Is mod.py complete?" in out and "[do] Part: reading" in out and "method-skill" in out,
          f"before any node, the first split is questioned: {out}")
    refused("not_ready", 2, "done", "1", "--task", task)
    code, out, _ = ad("plan", "--stands", "--task", task)
    check("the split of the question holds" in out, f"the answer that it holds is recorded: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 1", f"next hands out the first node: {out[:80]}")
    for words in ("Is mod.py complete?", "Put w1 into mod.py.", "1. mod.py exists", "- mod.py", has("w1"), "## Result",
                  "## Not as expected", os.path.join(task, "responses", "1.md"), "done 1 --task", "try 1 of 2"):
        check(words in out, f"the brief holds {words!r}")
    check(read(os.path.join(task, "briefs", "1.md")).strip() in out, "the brief is kept in the task folder")
    refused("not_ready", 2, "done", "2", "--task", task)
    refused("not_ready", 2, "done", "9", "--task", task)
    refused("not_ready", 2, "done", "top", "--task", task)
    err = refused("response_invalid", 2, "done", "1", "--task", task)
    check("## Needs" in err, "done without a response names the five headings")
    write(os.path.join(task, "responses", "1.md"), "## Result\nDone.\n## Evidence\nmod.py\n")
    err = refused("response_invalid", 2, "done", "1", "--task", task)
    check("Not as expected, Needs" in err, f"a response that lacks headings names them: {err}")
    respond(task, "1", result="x" * 1600)
    err = refused("response_invalid", 2, "done", "1", "--task", task)
    check("1600 characters" in err, "a Result that is too long is refused")
    respond(task, "1")
    err = refused("check_failed", 1, "done", "1", "--task", task)
    check("the word is not in the file" in err and "try 1 of 2" in err, f"a failed check shows the end of its log: {err}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 1" and "try 2 of 2" in out, "next gives the same node again after a failed check")
    code, out, _ = do(root, task, "1")
    check(code == 0 and out.startswith("DONE 1 (1 of 3") and "The task ends when `next` prints `report`" in out,
          f"done passes when the check passes, and says when the task ends: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 2" and "reading-skill" in out and "- names the word" in out,
          "a node with check points gets them, and its skill, in the brief")
    write(os.path.join(task, "responses", "2.md"), "**Result**\nThe word is w2.\nEvidence:\nmod.py\n### Not as expected\nNone.\n## Needs\nnone\n**Follow-ups**\nNone\n")
    code, out, _ = ad("done", "2", "--task", task)
    check(code == 0 and "taken on your word" in out, f"headings in bold or with a colon are taken, and points are not run: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 3" and os.path.join(task, "responses", "2.md") in out and "characters)" in out,
          "a node is handed out after what it depends on, with links to those results and their size")
    do(root, task, "3")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION synthesise top" and "Is mod.py complete?" in out and "do not work from memory" in out
          and os.path.join(task, "responses", "2.md") in out and os.path.join(task, "responses", "top.md") in out
          and "done top --task" in out, f"with every node done the whole is pulled together, not ended: {out}")
    check(not os.path.isfile(os.path.join(task, "report.md")), "and there is no report before that")
    respond(task, "top", result="mod.py is complete.")
    code, out, _ = ad("done", "top", "--task", task)
    check(code == 0 and "ACTION report" in out and "FINISHED" in out and "## Answer\n\nmod.py is complete." in out
          and "The word is w2." in out and "Nothing." in out, f"its answer ends the task with the report: {out[:300]}")
    check(read(os.path.join(task, "report.md")).strip() in out, "the report is kept in the task folder")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION report", "asked again, next gives the report again")
    events = [json.loads(line)["event"] for line in read(os.path.join(task, "log.jsonl")).splitlines()]
    check(events.count("node_done") == 4 and events.count("check_failed") == 1 and events[0] == "started"
          and events[1] == "challenge" and events.count("synthesise") == 1 and events[-1] == "report",
          f"the log holds one line per event: {events}")
    with open(os.path.join(root, "mod.py"), encoding="utf-8") as f:
        ours = f.read().count("# w")
    check(ours == 2 and tree(root) != before, "the test's own edits are the only change to the workspace")


def test_the_script_changes_no_workspace_file():
    root = workspace("untouched")
    task = start(root, [node("1"), node("2")], begin=False)
    before = tree(root)
    ad("next", "--task", task)
    ad("plan", "--stands", "--task", task)
    ad("next", "--task", task)
    respond(task, "1")
    ad("done", "1", "--task", task)  # fails: the word is not there
    ad("status", "--task", task)
    ad("plan", "--stands", "--task", task)
    check(tree(root) == before, "start, next, a failed done, status and plan leave every workspace file as it was")


# ------------------------------------------------------------------ a context refresh

def test_a_new_session_carries_on():
    root = workspace("refresh")
    task = start(root, [node("1"), node("2", depends=["1"]), node("3")])
    ad("next", "--task", task)
    do(root, task, "1")
    ad("next", "--task", task)  # node 2 is handed out; the context is lost here
    code, out, _ = ad("status", cwd=root)
    check(code == 0 and task in out and "1 done" in out and "1 running" in out and "1 pending" in out,
          f"status without --task finds the one task of the workspace: {out}")
    check(re.search(r"1 +done +\[do\] Part: a thing - Done\.", out) and re.search(r"2 +running .*try 1 of 2", out),
          f"status shows each node's state and the first line of a result: {out}")
    code, out, _ = ad("next", cwd=root)
    check(action(out) == "ACTION do 2" and "handed out before" in out, "next gives the running node again, not a new one")
    do(root, task, "2")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 3", "and the work goes on from there")
    refused("no_task", 2, "status", cwd=TMP)
    start(root, [node("1")], begin=False)  # a second task in the same workspace
    err = refused("no_task", 2, "status", cwd=root)
    check(task in err, "with several tasks, the command asks which and lists them")


# ------------------------------------------------------------------ a node that fails twice

def test_two_failed_checks_lead_to_a_split():
    root = workspace("fails")
    task = start(root, [node("1"), node("2", depends=["1"]), node("3")])
    ad("next", "--task", task)
    respond(task, "1")
    refused("check_failed", 1, "done", "1", "--task", task)
    err = refused("check_failed", 1, "done", "1", "--task", task)
    check("try 2 of 2" in err and "the plan has to change" in err, f"the second failure says the plan has to change: {err[-300:]}")
    refused("not_ready", 2, "done", "1", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION reassess 1" and '"kind": "split"' in out and os.path.join(task, "logs", "1-2.log") in out,
          f"next asks for a changed plan before any other node: {out[:200]}")
    code, out, _ = ad("plan", "--task", task)
    check("nothing was changed" in out, "plan with an unchanged file says so")

    def split(nodes):
        nodes[0] = {"id": "1", "title": "Part: a thing", "kind": "split", "goal": "Put w1 into mod.py."}
        nodes += [node("1a", parent="1"), node("1b", parent="1", depends=["1a"])]
    code, out, _ = change(task, split)
    check(code == 0 and "node 1 changed" in out and "node 1a added to node 1" in out, f"the split is applied: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION challenge 1" and "[do] Part: a thing" in out, f"the new split is questioned first: {out[:200]}")
    ad("plan", "--stands", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 1a" and "try 1 of 2" in out and "It is a part of:" in out and "node 1, Part: a thing" in out,
          f"and its parts are handed out with their own tries, each knowing what it is a part of: {out[:300]}")
    do(root, task, "1a")
    ad("next", "--task", task)
    do(root, task, "1b")
    code, out, _ = finish(task, "1")
    check(code == 0 and out.startswith("DONE 1 "), f"the node is finished from its parts: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 2", f"and what waited for it goes on: {out[:80]}")


def test_a_failed_node_can_be_given_up():
    root = workspace("given-up")
    task = start(root, [node("1"), node("2", depends=["1"]), node("3", depends=["2"]), node("4")])
    ad("next", "--task", task)
    respond(task, "1")
    ad("done", "1", "--task", task)
    ad("done", "1", "--task", task)
    code, out, _ = ad("plan", "--stands", "--task", task)
    check(code == 0 and "node 1 is given up" in out, f"plan --stands gives a failed node up: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 4", "the nodes that do not need it go on")
    code, out, _ = ad("status", "--task", task)
    check("2 blocked" in out and "needs node 1, which was given up" in out, f"status names the nodes behind it: {out}")
    do(root, task, "4")
    code, out, _ = finish(task)
    check("ACTION report" in out and "given up after 2 failed checks" in out and "needs node 1" in out,
          f"the report names what was not finished and why: {out}")


def test_a_check_that_hangs_is_stopped():
    root = workspace("hangs")
    write(os.path.join(root, "sleep.py"), "import time\ntime.sleep(60)\n")
    task = start(root, [node("1", check_cmd=f"{PY} sleep.py")])
    ad("next", "--task", task)
    respond(task, "1")
    err = refused("check_failed", 1, "done", "1", "--task", task, env={"AD_CHECK_TIMEOUT_S": "1"})
    check("ran past 1 s and was stopped" in err, f"a check past its time limit is stopped and counts as failed: {err[:200]}")


# ------------------------------------------------------------------ the plan changes

def test_what_a_node_reports_is_judged_before_the_work_goes_on():
    root = workspace("reports")
    task = start(root, [node("1"), node("2")])
    ad("next", "--task", task)
    code, out, _ = do(root, task, "1", unexpected="mod.py has a second copy in old/.", needs="Which copy is live?")
    check(code == 0 and "reports something under Not as expected and Needs" in out, f"done says what the response reports: {out}")
    code, out, _ = ad("status", "--task", task)
    check("node 1, not as expected: mod.py has a second copy" in out and "node 1, needs: Which copy" in out, "status shows it")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION reassess 1" and "not as expected: mod.py has a second copy" in out and "you decide what it means for the plan" in out
          and "kind `ask`" in out, f"next asks for a judgement before it hands out another node: {out}")
    ad("plan", "--stands", "--task", task)
    code, out, _ = ad("status", "--task", task)
    check("second copy" not in out, "plan --stands says the plan was looked at, and it is shown no more")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 2", "and the work goes on")
    do(root, task, "2", needs="A third copy turned up.")
    code, out, _ = change(task, lambda nodes: nodes.append(node("3")))
    check(code == 0 and "node 3 added" in out, "a changed plan answers a report as well")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 3", f"and its new node is handed out: {out[:80]}")


def test_the_plan_can_change_but_done_work_stays():
    root = workspace("changes")
    task = start(root, [node("1"), node("2"), node("3")])
    path = os.path.join(task, "plan.json")
    ad("next", "--task", task)
    do(root, task, "1")
    plan = json.load(open(path))
    plan["nodes"] = [n for n in plan["nodes"] if n["id"] != "1"]
    write(path, json.dumps(plan))
    err = refused("plan_invalid", 2, "plan", "--task", task)
    check("done and cannot be removed" in err, "a done node cannot be removed")
    plan["nodes"] = [dict(node("1"), goal="Something else.")] + plan["nodes"]
    write(path, json.dumps(plan))
    err = refused("plan_invalid", 2, "plan", "--task", task)
    check("cannot change" in err, "a done node's goal cannot change")
    plan["nodes"] = [node("1"), dict(node("2"), check_cmd=has("start")), node("4", depends=["1"])]
    write(path, json.dumps(plan))
    code, out, _ = ad("plan", "--task", task)
    check(code == 0 and "node 3 removed" in out and "node 4 added" in out and "node 2: its check was changed" in out,
          f"a node is added, one removed and one changed: {out}")
    write(path, '{"question": "q", "nodes": []}')
    refused("plan_invalid", 2, "plan", "--task", task)
    code, out, _ = ad("status", "--task", task)
    check("3 nodes" in out and "1 done" in out, "a refused plan changes nothing")
    write(path, json.dumps(plan))
    for i in ("2", "4"):
        ad("next", "--task", task)
        do(root, task, i, word="start" if i == "2" else None)
    code, out, _ = finish(task)
    check("ACTION report" in out and "- node 2" in out.split("Checks that were changed")[1],
          "the report names the node whose check was changed")
    code, out, _ = change(task, lambda nodes: nodes.append(node("5")))
    check("the question is open again" in out, f"a node added after the report opens the task again: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 5", "and it is handed out")
    do(root, task, "5")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION synthesise top", "and the whole is pulled together again with it")


# ------------------------------------------------------------------ the tree

def tree_task(name, **top):
    """A look first, a part that is split by what the look finds, and a part after it."""
    root = workspace(name)
    task = start(root, [node("1", "Look: what is there"),
                        {"id": "2", "title": "Body: the parts the look finds", "kind": "split", "depends": ["1"],
                         "goal": "What does each thing the look found hold?"},
                        node("3", "End: the count", depends=["2"])], **top)
    return root, task


def test_a_split_node_is_split_when_its_results_are_in():
    root, task = tree_task("tree")
    code, out, _ = ad("status", "--task", task)
    check(re.search(r"2 +pending +\[split\] Body: .*\(to be split after 1\)", out), f"status shows the node that is still to be split: {out}")
    ad("next", "--task", task)
    do(root, task, "1")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION split 2" and os.path.join(task, "responses", "1.md") in out and '"parent": "2"' in out
          and "not from memory" in out, f"with its results in, the split node asks for its parts: {out}")
    err = refused("not_split", 2, "plan", "--stands", "--task", task)
    check('"parent": "2"' in err, f"a split node without parts cannot stand: {err}")
    refused("not_ready", 2, "done", "2", "--task", task)
    code, out, _ = change(task, lambda nodes: nodes.extend([node("2a", parent="2"), node("2b", parent="2")]))
    check(code == 0 and "node 2a added to node 2" in out, f"its parts are added: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION challenge 2" and "What does each thing the look found hold?" in out,
          f"the new tranche is questioned once before its nodes start: {out}")
    code, out, _ = change(task, lambda nodes: nodes.append(node("2c", parent="2")))
    check(code == 0 and "node 2c added to node 2" in out, "what the challenge finds missing is added")
    for i in ("2a", "2b"):
        code, out, _ = ad("next", "--task", task)
        check(action(out) == f"ACTION do {i}", f"its parts are done before the node after it: {out[:80]}")
        do(root, task, i, follow="none" if i != "2b" else "- The old/ folder was never read.\n- A nicer name for mod.py.")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION reassess 2b" and "F1 (node 2b): The old/ folder was never read." in out
          and "score F1=N F2=N --why" in out and "At 5 or more" in out,
          f"what a result shows is worth following is judged when it comes in, before the next node: {out}")
    err = refused("undecided", 2, "plan", "--stands", "--task", task)
    check("F2 (node 2b)" in err and "score F1=N F2=N" in err, f"the plan cannot stand while a follow-up is open: {err}")
    code, _, err = ad("score", "F1=N", "F2=N", "--why", "<your reason>", "--task", task)
    check(code == 2 and "is not a score" in err, f"the score command as printed is not accepted: {err}")
    refused("usage", 2, "score", "F1=7", "--why", "no", "--task", task)
    refused("usage", 2, "score", "F9=7", "--why", "The answer needs it.", "--task", task)
    refused("usage", 2, "score", "F1=11", "--why", "The answer needs it.", "--task", task)
    code, out, _ = ad("score", "F1=7", "f2=2", "--why", "old/ may hold parts; the name does not matter.", "--task", task)
    check(code == 0 and "F1: 7, taken up as node F1" in out and "F2: 2, parked" in out and "0 follow-up(s)" in out,
          f"one command decides both: at the threshold a node is added, below it the follow-up is parked: {out}")
    plan = json.load(open(os.path.join(task, "plan.json")))
    made = plan["nodes"][-1]
    check(made["id"] == "F1" and made["parent"] == "2" and made["from"] == ["F1"] and "The old/ folder was never read." in made["goal"]
          and os.path.join(task, "responses", "2b.md") in made["goal"], f"the node is written into plan.json, in the same tranche: {made}")
    refused("usage", 2, "score", "F1=2", "--why", "The answer does not need it.", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 2c", f"with the follow-ups decided the work goes on: {out[:80]}")
    do(root, task, "2c")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do F1", f"the follow-up is done as a node before its tranche is pulled together: {out[:80]}")
    refused("not_ready", 2, "done", "2", "--task", task)
    respond(task, "F1", result="old/ holds nothing.")
    ad("done", "F1", "--task", task)
    code, out, _ = finish(task, "2", result="Each thing holds a word.")
    check(code == 0 and out.startswith("DONE 2 "), f"then the node is finished from its parts: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 3" and os.path.join(task, "responses", "2.md") in out,
          f"and the node after it builds on its answer: {out[:80]}")
    do(root, task, "3")
    code, out, _ = ad("score", "F2=6", "--why", "The user asked for the nicer name.", "--task", task)
    check(code == 0 and "F2: 6, taken up as node F2" in out and "node 2 (Body: the parts the look finds) is open again" in out,
          f"a parked follow-up can be scored again, and that opens its node again: {out}")
    ad("next", "--task", task)
    respond(task, "F2")
    ad("done", "F2", "--task", task)
    finish(task, "2")
    code, out, _ = finish(task, result="Three things, one word each.")
    check("FINISHED" in out and "#### 2a Part: a thing" in out and "### 2 Body:" in out and "Each thing holds a word." not in out.split("### 3")[1],
          f"the report shows the tree: {out}")
    events = [json.loads(line) for line in read(os.path.join(task, "log.jsonl")).splitlines()]
    check([e["node"] for e in events if e["event"] == "challenge"] == ["top", "2"]
          and [e["node"] for e in events if e["event"] == "split"] == ["2"]
          and [e["node"] for e in events if e["event"] == "synthesise"] == ["2", "2", "top"]
          and [e["taken"] for e in events if e["event"] == "scored"] == [["F1"], ["F2"]], "the log holds the tree's events")


def test_the_threshold_rises_and_parked_work_is_offered():
    root = workspace("threshold")
    code, out, _ = ad("start", "--root", root, "--plan", plan_file(root, [node("1")]), "--necessity", "4:6", "--raise-every", "2")
    task = out.splitlines()[0].split(" ", 1)[1]
    ad("next", "--task", task)
    ad("plan", "--stands", "--task", task)
    ad("next", "--task", task)
    do(root, task, "1", follow="\n".join(f"- thing {k}" for k in range(1, 7)))
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION reassess 1" and "At 4 or more" in out, f"the user's threshold is used: {out}")
    ad("score", "F1=4", "F2=4", "F3=3", "--why", "The first two add parts.", "--task", task)
    code, out, _ = ad("score", "F4=4", "F5=5", "--why", "The answer is better with them.", "--task", task)
    check("threshold of 5" in out and "F4: 4, parked" in out and "F5: 5, taken up" in out,
          f"after two follow-ups were taken up the threshold is a step higher: {out}")
    code, out, _ = ad("status", "--task", task)
    check("3 taken up, 2 parked, 1 not decided" in out and "at a score of 5 or more" in out and "F6 (node 1): thing 6" in out,
          f"status shows where the follow-ups stand: {out}")
    ad("score", "F6=1", "--why", "It is only pleasant to have.", "--task", task)
    for i in ("F1", "F2", "F5"):
        ad("next", "--task", task)
        respond(task, i)
        ad("done", i, "--task", task)
    code, out, _ = finish(task)
    offer = out.split("## Follow-ups that were not taken up")[1]
    check("Offer the user the follow-ups" in out and offer.index("F4") < offer.index("F3") < offer.index("F6")
          and "[parked, score 4: The answer is better with them.]" in offer and "F5" not in offer,
          f"the report offers what was parked, the highest score first: {offer}")


def test_the_deliverable_is_finished_when_the_whole_is_pulled_together():
    root = workspace("deliver")
    refused("plan_invalid", 2, "start", "--root", root, "--name", "x", "--plan", plan_file(root, [node("1")], "bad.json", deliverable=""))
    code, out, _ = ad("start", "--root", root, "--name", "none", "--plan", plan_file(root, [node("1")], "none.json"))
    check("names no `deliverable`" in out, f"start says when the plan names no deliverable: {out}")
    task = start(root, [node("1")], deliverable="out/report.md")
    code, out, _ = ad("next", "--task", task)
    check("`out/report.md` is finished last" in out, f"the brief says when the deliverable is finished: {out}")
    write(os.path.join(root, "out", "report.md"), "a draft")
    os.utime(os.path.join(root, "out", "report.md"), (1, 1))  # written long before the whole is pulled together
    do(root, task, "1")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION synthesise top" and "Write the final `out/report.md` now" in out and "the draft of 7 bytes" in out
          and "last step" in out, f"the last step hands out the deliverable: {out}")
    respond(task, "top")
    err = refused("deliverable", 2, "done", "top", "--task", task)
    check("has not been touched since the parts were finished" in err, f"a draft from before does not finish the task: {err}")
    write(os.path.join(root, "out", "report.md"), "the final report")
    code, out, _ = ad("done", "top", "--task", task)
    check(code == 0 and "FINISHED" in out and "`out/report.md`" in out, f"once the file is written, the task is finished: {out[:300]}")
    refused("plan_invalid", 2, "start", "--root", root, "--name", "y", "--plan",
            plan_file(root, [node("1")], "own.json", deliverable=".atomic-decompose/x/report.md"))


def test_a_follow_up_counts_only_while_its_node_can_finish():
    root = workspace("lost")
    task = start(root, [node("1")])
    refused("plan_invalid", 2, "start", "--root", root, "--name", "x", "--plan", plan_file(root, [node("1", **{"from": ["F1"]})], "from.json"))
    ad("next", "--task", task)
    do(root, task, "1", follow="Look at the other file.")
    plan = json.load(open(os.path.join(task, "plan.json")))
    plan["nodes"][0]["from"] = ["F1"]
    write(os.path.join(task, "plan.json"), json.dumps(plan))
    err = refused("plan_invalid", 2, "plan", "--task", task)
    check("was in the plan before" in err, f"a node of the first plan cannot take a follow-up up: {err}")
    err = refused("plan_edited", 2, "score", "F1=7", "--why", "The answer needs the other file.", "--task", task)
    plan["nodes"][0].pop("from")
    plan["nodes"].append(node("2", **{"from": ["F7"]}))
    write(os.path.join(task, "plan.json"), json.dumps(plan))
    refused("plan_invalid", 2, "plan", "--task", task)
    plan["nodes"][-1]["from"] = ["F1"]
    write(os.path.join(task, "plan.json"), json.dumps(plan))
    refused("plan_edited", 2, "plan", "--stands", "--task", task)
    code, out, _ = ad("plan", "--task", task)
    check(code == 0 and "node 2 added" in out, f"a node written by hand that names the follow-up takes it up: {out}")
    ad("next", "--task", task)
    for _ in range(2):  # node 2 fails its check twice
        respond(task, "2")
        ad("done", "2", "--task", task)
    ad("plan", "--stands", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION reassess 1" and "F1 (node 1): Look at the other file." in out,
          f"a follow-up whose node was given up is undecided again: {out}")
    ad("score", "F1=3", "--why", "Node 2 could not be done.", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION synthesise top" and "not finished: node 2" in out, f"and the whole is pulled together without it: {out}")
    respond(task, "top")
    code, out, _ = ad("done", "top", "--task", task)
    check("F1 (node 1): Look at the other file. [parked, score 3" in out, f"and the report lists it: {out}")


# ------------------------------------------------------------------ the user is a source

def test_a_question_to_the_user_holds_only_what_needs_it():
    root = workspace("ask")
    task = start(root, [{"id": "1", "title": "Owner: which copy", "kind": "ask", "goal": "Which copy of mod.py is live?"},
                        node("2", depends=["1"]), node("3")])
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION ask 1" and "Which copy of mod.py is live?" in out and "assume nothing" in out
          and os.path.join(task, "responses", "1.md") in out, f"an ask node is put to the user: {out}")
    err = refused("response_invalid", 2, "done", "1", "--task", task)
    check("the other work goes on" in err, f"without an answer it is not done: {err}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 3", f"the work that does not need the answer goes on: {out[:80]}")
    do(root, task, "3")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION wait" and "node 1: Which copy of mod.py is live?" in out and "### 3 Part: a thing" in out
          and "## Questions to the user without an answer\n\n- 1 Owner: which copy" in out and "FINISHED" not in out,
          f"then the run waits, with the question and the report so far: {out}")
    code, out, _ = ad("status", "--task", task)
    check("Questions put to the user and not answered" in out and "1 asked" in out, f"status shows the open question: {out}")
    write(os.path.join(task, "responses", "1.md"), "The one in src/.\n")
    code, out, _ = ad("done", "1", "--task", task)
    check(code == 0 and "the user's answer is recorded" in out, f"the answer is the node's result: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 2" and os.path.join(task, "responses", "1.md") in out, "and what waited for it goes on")
    do(root, task, "2")
    code, out, _ = finish(task)
    check("### 1 Owner: which copy\n\nThe one in src/." in out, f"the report holds the answer: {out}")


# ------------------------------------------------------------------ a later node breaks an earlier one

def test_the_checks_of_a_tranche_run_again_when_it_is_pulled_together():
    root = workspace("broken")
    task = start(root, [node("1"), node("2")])
    ad("next", "--task", task)
    do(root, task, "1")
    ad("next", "--task", task)
    write(os.path.join(root, "mod.py"), "# w2\n")  # node 2 overwrites what node 1 put there
    respond(task, "2")
    ad("done", "2", "--task", task)
    ad("next", "--task", task)
    respond(task, "top")
    err = refused("check_failed", 1, "done", "top", "--task", task)
    check("node(s) 1 passed before and fails now" in err, f"an earlier check that fails now stops the end: {err}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 1" and "Its check passed before and fails now" in out and os.path.join(task, "logs", "1-again.log") in out,
          f"the broken node is handed out again for repair: {out[:300]}")
    do(root, task, "1")
    code, out, _ = finish(task)
    check(code == 0 and "FINISHED" in out, "and after the repair the task ends")


def test_what_models_write_under_the_headings():
    import importlib.util
    spec = importlib.util.spec_from_file_location("decompose", SCRIPT)
    d = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(d)
    got = d.sections("## Result\nreal\n## Evidence\nCommand: x\nResult:\n3 passed\n**Not as expected:**\nnone\n"
                     "Needs: none\n## 5. Follow up\n- a\n### Needs\n- b\n")
    check(got["result"] == "real" and "3 passed" in got["evidence"] and got["needs"] == "none"
          and got["not as expected"] == "none" and d.items(got["follow up"]) == ["a", "### Needs", "b"],
          f"the first heading of a name counts, and the forms models write are read: {got}")
    text = "- none\n- look at x\n  and at y too\n```\npytest -q\n```\n+ z\nNo follow-ups.\n1. No test covers the parser\n"
    check(d.items(text) == ["look at x and at y too", "z", "No test covers the parser"], f"follow-up lines: {d.items(text)}")
    check(d.items("None at this time.") == [] and d.says_nothing("- none\n- none") and not d.says_nothing("-")
          and not d.says_nothing("<!-- -->"), "a section that says none has no follow-up; an empty bullet says nothing")


def test_nodes_are_handed_to_sub_agents():
    root = workspace("many")
    nodes = [node("1", files=["mod.py"]), node("2", files=["mod.py"]), node("3"), node("4", depends=["3"]), node("5")]
    code, out, _ = ad("start", "--root", root, "--plan", plan_file(root, nodes, context="Use has.py to look into files."))
    task = out.splitlines()[0].split(" ", 1)[1]
    code, out, _ = ad("next", "--many", "3", "--task", task)
    check(action(out) == "ACTION challenge top", f"with sub-agents too, the split is questioned first: {out[:80]}")
    ad("plan", "--stands", "--task", task)
    code, out, _ = ad("next", "--many", "3", "--task", task)
    check(action(out) == "ACTION delegate (3" and all(os.path.join(task, "briefs", f"{i}.md") in out for i in "135")
          and "briefs/2.md" not in out.replace(os.sep, "/") and "next --many 3" in out,
          f"up to three nodes that share no file and need no open node are handed out: {out}")
    text = read(os.path.join(task, "briefs", "3.md"))
    check("Use has.py to look into files." in text and "That ends your work." in text, f"a sub-agent's brief carries the context and its end: {text}")
    code, out, _ = ad("next", "--many", "3", "--task", task)
    check(out.count("handed out before and not finished") == 3, "asked again, the same three are out")
    import concurrent.futures
    add(root, "w1 w3 w5")
    for i in "135":
        respond(task, i, follow=f"A thing node {i} saw.", needs="none" if i != "5" else "Which file is live?")
    with concurrent.futures.ThreadPoolExecutor(3) as pool:  # three sub-agents finish at the same moment
        got = list(pool.map(lambda i: ad("done", i, "--task", task), "135"))
    check(all(code == 0 and "say that it is done and stop" in out and "Now run" not in out for code, out, _ in got),
          f"done in a sub-agent ends its work and sends it nowhere: {got}")
    state = json.load(open(os.path.join(task, "state.json")))
    check(sorted(f["id"] for f in state["followups"]) == ["F1", "F2", "F3"] and not os.path.exists(os.path.join(task, "lock"))
          and all(state["nodes"][i]["state"] == "done" for i in "135"), f"three results at once are all kept: {state['followups']}")
    code, out, _ = ad("next", "--many", "3", "--task", task)
    check(out.startswith("ACTION reassess 1 3 5\n") and "node 5, needs: Which file is live?" in out and "score F1=N F2=N F3=N" in out,
          f"what the sub-agents reported is judged by the coordinator, in one go, before more is handed out: {out[:80]}")
    ad("score", "F1=2", "F2=2", "F3=2", "--why", "None of them adds to the answer.", "--task", task)
    ad("plan", "--stands", "--task", task)
    code, out, _ = ad("next", "--many", "3", "--task", task)
    check(action(out) == "ACTION delegate (2" and "briefs/2.md" in out.replace(os.sep, "/") and "briefs/4.md" in out.replace(os.sep, "/"),
          f"then the nodes that waited: {out}")
    for i in "24":
        do(root, task, i)
    code, out, _ = ad("next", "--many", "3", "--task", task)
    check(action(out) == "ACTION synthesise top" and "score F" not in out,
          f"with no node left, --many gives the coordinator the whole to pull together: {out[:80]}")
    refused("usage", 2, "next", "--many", "-1", "--task", task)


# ------------------------------------------------------------------ the trial runner (TDD C-7, API-12)

TRIAL_DIR = os.path.join(HERE, "trial")
TRIAL = os.path.join(TRIAL_DIR, "trial.py")
TASKS_DIR = os.path.join(HERE, "tasks")


def trial_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("trial", TRIAL)
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    return t


def trial_cli(*args, stdin=None):
    """(exit code, stdout, stderr) of one command of the trial runner."""
    p = subprocess.run([sys.executable, TRIAL, *args], capture_output=True, text=True, encoding="utf-8", input=stdin)
    return p.returncode, p.stdout, p.stderr


def trial_refused(code, *args):
    got, out, err = trial_cli(*args)
    check(got == 2 and f"ERROR [{code}]" in err, f"`trial {args[0]}` is refused with [{code}], exit 2: {got} {err[:300]}")
    return err


def make_task(tasks, which, tid, kind="code", size="small", parts=3):
    """A DM-10 task folder under a made-up tasks folder; the id is returned."""
    root = os.path.join(tasks, which, tid)
    write(os.path.join(root, "task.md"), f"# {tid}\n\nThere is no user to ask: decide for yourself.\nWrite the things.\n")
    write(os.path.join(root, "workspace", "start.txt"), "a starting file\n")
    write(os.path.join(root, "hidden", "test_p1.py"), "assert True\n")
    if kind == "code":
        listed = [{"id": f"p{i}", "title": f"Part {i}", "tests": {"needs": [f"p{i}.txt"], "smoke": "true", "cmd": "true"}}
                  for i in range(1, parts + 1)]
        spec = {"kind": kind, "size": size, "parts": listed}
    else:
        listed = [{"id": f"p{i}", "title": f"Part {i}", "facts": [f"fact {i}"]} for i in range(1, parts + 1)]
        spec = {"kind": kind, "size": size, "parts": listed,
                "source": {"pi": "Your one source is the command `wiki`.", "cursor": "Your source is the web."}}
    write(os.path.join(root, "parts.json"), json.dumps(spec))
    return tid


def fake_skill(name):
    """A skill folder whose engine only records the arguments it was called with, beside itself."""
    root = os.path.join(TMP, name, "atomic decompose skill")  # a space: paths with spaces must work
    write(os.path.join(root, "SKILL.md"), "---\nname: atomic-decompose\n---\n")
    write(os.path.join(root, "scripts", "decompose.py"),
          'import sys\nVERSION = "9.9.9"\nopen(sys.argv[0] + ".args", "w").write(" ".join(sys.argv[1:]))\n')
    return root


def home_folder(name):
    home = os.path.join(TMP, name, "home dir")
    os.makedirs(home, exist_ok=True)
    return home


def cursor_prepare(t, tasks, skill, home, out, arm, tid="t1", **kw):
    said = []
    trial = t.prepare("cursor", tid, arm, 1, out, tasks_dir=tasks, skill_dir=skill, home=home, say=said.append, **kw)
    return trial, "\n".join(said)


def test_trial_task_loads_and_each_fault_is_named():
    t = trial_module()
    tasks = os.path.join(TMP, "tasks-load")
    folder = os.path.join(tasks, "judged", make_task(tasks, "judged", "t1"))
    task = t.load_task(folder)
    check(task["id"] == "t1" and task["set"] == "judged" and len(task["parts"]["parts"]) == 3 and "no user" in task["text"],
          f"a task folder with every DM-10 file loads: {task['id']} {task['set']}")
    make_task(tasks, "judged", "r1", kind="research")
    check(t.load_task(os.path.join(tasks, "judged", "r1"))["parts"]["kind"] == "research", "a research task loads without hidden/")

    def fault(code, tid, change):
        root = os.path.join(tasks, "judged", make_task(tasks, "judged", tid))
        change(root)
        try:
            t.load_task(root)
            check(False, f"[{code}] a task folder with that fault is refused")
        except t.Refusal as e:
            check(e.code == code and tid in str(e), f"the fault is named with its file [{code}]: [{e.code}] {e}")

    fault("task", "gone", lambda r: shutil.rmtree(r))
    fault("task-md", "no-md", lambda r: os.remove(os.path.join(r, "task.md")))
    fault("task-md", "empty-md", lambda r: write(os.path.join(r, "task.md"), "\n"))
    fault("workspace", "no-ws", lambda r: shutil.rmtree(os.path.join(r, "workspace")))
    fault("parts-json", "no-parts", lambda r: os.remove(os.path.join(r, "parts.json")))
    fault("parts-json", "bad-json", lambda r: write(os.path.join(r, "parts.json"), "{"))
    fault("parts-json", "no-kind", lambda r: write(os.path.join(r, "parts.json"), json.dumps({"size": "small", "parts": [{"id": "a"}]})))
    fault("parts-json", "no-tests", lambda r: write(os.path.join(r, "parts.json"),
                                                   json.dumps({"kind": "code", "size": "small", "parts": [{"id": "a", "title": "A"}]})))
    fault("parts-json", "no-source", lambda r: write(os.path.join(r, "parts.json"),
                                                    json.dumps({"kind": "research", "size": "small",
                                                                "parts": [{"id": "a", "title": "A", "facts": ["f"]}]})))
    fault("parts-json", "twice", lambda r: write(os.path.join(r, "parts.json"), json.dumps(
        {"kind": "code", "size": "small", "parts": [{"id": "a", "title": "A", "tests": {"needs": [], "smoke": "x", "cmd": "y"}}] * 2})))
    fault("hidden", "no-hidden", lambda r: shutil.rmtree(os.path.join(r, "hidden")))
    digest = t.folder_hash(folder)
    check(re.fullmatch(r"[0-9a-f]{64}", digest) and digest == t.folder_hash(folder), "a task folder's hash is a stable SHA-256")
    write(os.path.join(folder, "hidden", "more.py"), "assert 1\n")
    check(t.folder_hash(folder) != digest, "and a changed file changes it")


def test_trial_tasks_in_the_repository():
    """FR-1, FR-2, FR-7, FR-4: every task folder present has the files of DM-10; the judged set, once frozen, has its
    shape, and every judged task says that there is no user. Nothing is asked of a tasks folder that is not there."""
    t = trial_module()
    tasks = {which: [t.load_task(folder) for folder in t.list_tasks(TASKS_DIR, which)] for which in ("judged", "tuning")}
    lock_path = os.path.join(TASKS_DIR, t.LOCK)
    if os.path.exists(lock_path):
        lock = json.load(open(lock_path, encoding="utf-8"))
        cells = {}
        for task in tasks["judged"]:
            cells.setdefault((task["parts"]["kind"], task["parts"]["size"]), []).append(task["id"])
        check(len(cells) == 6 and all(len(v) == 3 for v in cells.values()),
              f"the judged set has 2 kinds by 3 sizes by 3 tasks: {cells}")
        check(all((task["parts"]["kind"], task["parts"]["size"]) in {(k["parts"]["kind"], k["parts"]["size"]) for k in tasks["tuning"]}
                  for task in tasks["judged"]), "the tuning set has at least one task of each kind at each size")
        check(set(lock["tasks"]) == {task["id"] for task in tasks["judged"]}
              and all(t.folder_hash(task["folder"]) == lock["tasks"][task["id"]] for task in tasks["judged"]),
              "every judged task matches judged.lock.json")
        for task in tasks["judged"]:
            low, high = lock["bounds"][task["parts"]["size"]]
            check(low <= len(task["parts"]["parts"]) <= high, f"{task['id']} is within its size bounds")
    for task in tasks["judged"]:
        check(re.search(r"\bno (user|task giver)\b", task["text"], re.I), f"{task['id']}: task.md states that there is no user")


def test_trial_freeze_and_the_judged_set():
    t = trial_module()
    tasks = os.path.join(TMP, "tasks-freeze")
    for tid, size, n in (("s1", "small", 3), ("m1", "medium", 7), ("l1", "large", 12)):
        make_task(tasks, "judged", tid, size=size, parts=n)
    make_task(tasks, "tuning", "u1")
    bounds = {"small": [3, 5], "medium": [6, 9], "large": [10, 14]}
    said = []
    t.freeze(tasks, bounds=bounds, today="2026-12-18", dry_run=True, out=said.append)
    check(not os.path.exists(os.path.join(tasks, t.LOCK)) and "would write" in said[0], "freeze --dry-run writes nothing")
    lock = t.freeze(tasks, bounds=bounds, today="2026-12-18", out=said.append)
    on_disk = json.load(open(os.path.join(tasks, t.LOCK), encoding="utf-8"))
    check(on_disk == lock and lock["frozen"] == "2026-12-18" and lock["bounds"] == bounds and lock["replaced"] == []
          and set(lock["tasks"]) == {"s1", "m1", "l1"}, f"freeze writes DM-11: {lock}")
    code, _, err = trial_cli("freeze", "--tasks", tasks, "--small", "3", "5", "--medium", "6", "9", "--large", "10", "14")
    check(code == 2 and "ERROR [frozen]" in err, f"a second freeze is refused: {err[:200]}")
    skill = fake_skill("freeze-skill")
    out = os.path.join(TMP, "out freeze")
    home = home_folder("freeze")
    cursor_prepare(t, tasks, skill, home, out, "system", tid="s1", one_pass="always")
    write(os.path.join(tasks, "judged", "s1", "hidden", "test_p1.py"), "assert False\n")  # the judged task changes
    for arm in ("system", "bare"):
        trial_refused("changed", "prepare", "--pair", "cursor", "--task", "s1", "--arm", arm, "--n", "2", "--out", out,
                      "--tasks", tasks, "--skill", skill, "--home", home)
    os.remove(os.path.join(tasks, t.LOCK))
    trial_refused("not-frozen", "prepare", "--pair", "cursor", "--task", "s1", "--arm", "system", "--n", "2", "--out", out,
                  "--tasks", tasks, "--skill", skill, "--home", home, "--one-pass", "always")
    code, _, err = trial_cli("prepare", "--pair", "cursor", "--task", "s1", "--arm", "bare", "--n", "2", "--out", out,
                             "--tasks", tasks, "--skill", skill, "--home", home)
    check(code == 0, f"a bare run on a judged task needs no freeze (the bounds come from such runs): {err[:200]}")
    try:
        t.freeze(tasks, bounds={"small": [4, 5], "medium": [6, 9], "large": [10, 14]}, today="2026-12-18", out=said.append)
        check(False, "a task outside its size bounds is refused at freeze")
    except t.Refusal as e:
        check(e.code == "bounds" and "s1" in str(e), f"a task outside its size bounds is refused at freeze: {e}")
    t.freeze(tasks, bounds=bounds, today="2026-12-18", out=said.append)
    shutil.move(os.path.join(tasks, "judged", "s1"), os.path.join(TMP, "tasks-freeze-away"))
    make_task(tasks, "judged", "s2")
    lock = t.freeze(tasks, replace=("s1", "s2"), why="s1 leaked into a tuning run", today="2026-12-19", out=said.append)
    check(lock["frozen"] == "2026-12-18" and set(lock["tasks"]) == {"s2", "m1", "l1"}
          and lock["replaced"] == [{"task": "s1", "by": "s2", "date": "2026-12-19", "reason": "s1 leaked into a tuning run"}],
          f"a replaced task is recorded and the freeze date stays: {lock}")


def test_trial_prepare_both_arms():
    t = trial_module()
    tasks = os.path.join(TMP, "tasks-prepare")
    make_task(tasks, "tuning", "t1")
    make_task(tasks, "tuning", "r1", kind="research")
    skill = fake_skill("prepare-skill")
    home = home_folder("prepare")
    out = os.path.join(TMP, "out prepare")
    sys_trial, sys_said = cursor_prepare(t, tasks, skill, home, out, "system", one_pass="size", subagents=3)
    bare_trial, bare_said = cursor_prepare(t, tasks, skill, home, out, "bare")
    check(sys_trial == os.path.join(out, "cursor", "t1", "system-1-1") and bare_trial == os.path.join(out, "cursor", "t1", "bare-1-1"),
          f"<trial> is <out>/<pair>/<task>/<arm>-<n>-<attempt>: {sys_trial}")
    for trial in (sys_trial, bare_trial):
        ws = os.path.join(trial, "workspace")
        check(os.path.isfile(os.path.join(ws, "start.txt")) and not os.path.exists(os.path.join(ws, "hidden"))
              and not os.path.exists(os.path.join(ws, "parts.json")) and not os.path.exists(os.path.join(trial, "hidden")),
              f"prepare copies the workspace and neither hidden/ nor parts.json: {os.listdir(trial)}")
        hooks = json.load(open(os.path.join(ws, ".cursor", "hooks.json"), encoding="utf-8"))
        check(all(any("observe.py" in e["command"] and "observe.jsonl" in e["command"] for e in hooks["hooks"].get(ev, []))
                  for ev in ("sessionStart", "stop", "preCompact", "subagentStart")),
              f"the observer is in the trial's .cursor/hooks.json for the four events, in both arms: {hooks}")
    prompt = lambda said: said.split("Prompt:\n---\n", 1)[1]  # noqa: E731
    check(prompt(sys_said) == prompt(bare_said) and "Write the things." in prompt(sys_said) and "wiki" not in prompt(sys_said),
          "both arms print the same one prompt, the task text")
    check(f"Open this folder in Cursor: {os.path.join(sys_trial, 'workspace')}" in sys_said, "and the folder to open")
    sys_pre = json.load(open(os.path.join(sys_trial, "prepare.json"), encoding="utf-8"))
    bare_pre = json.load(open(os.path.join(bare_trial, "prepare.json"), encoding="utf-8"))
    check(sys_pre["settings"] == {"one_pass": "size", "subagents": 3} and bare_pre["settings"] == {"one_pass": None, "subagents": None}
          and sys_pre["prompt"] == bare_pre["prompt"], f"the settings as given, null in the bare arm: {bare_pre['settings']}")
    config = json.load(open(os.path.join(sys_trial, "workspace", ".atomic-decompose", "config.json"), encoding="utf-8"))
    check(config == {"one_pass": "size", "subagents": 3, "no_user": True}, f"the system arm's store holds config.json: {config}")
    check(not os.path.exists(os.path.join(bare_trial, "workspace", ".atomic-decompose")), "the bare arm has no store")
    copy = os.path.join(sys_trial, "workspace", ".cursor", "skills", "atomic-decompose")
    recorded = read(os.path.join(copy, "scripts", "decompose.py.args"))
    check(recorded == f"install cursor --project {os.path.join(sys_trial, 'workspace')}",
          f"the system arm's Cursor prepare runs the copied engine's `install cursor --project`: {recorded}")
    check(not os.path.exists(os.path.join(bare_trial, "workspace", ".cursor", "skills")), "the bare arm gets no skill")
    # research: the pair's source line, Pi names wiki and Cursor does not
    _, said_c = cursor_prepare(t, tasks, skill, home, out, "bare", tid="r1")
    pi_text = []
    for arm, extra in (("system", {"one_pass": "always"}), ("bare", {})):
        said_p = []
        t.prepare("pi", "r1", arm, 1, out, subagents=4, base_url="http://model host:8000/v1", model="small-model",
                  tasks_dir=tasks, skill_dir=skill, home=home, say=said_p.append, **extra)
        pi_text.append(prompt("\n".join(said_p)))
    check("wiki" in pi_text[0] and pi_text[0] == pi_text[1] and "wiki" not in prompt(said_c) and "the web" in prompt(said_c)
          and "Write the things." in pi_text[0], f"a research task: the Pi text names wiki, the Cursor text does not: {pi_text}")
    pi_sys, pi_bare = (os.path.join(out, "pi", "r1", f"{arm}-1-1") for arm in ("system", "bare"))
    same = all(read(os.path.join(pi_sys, "agent", f)) == read(os.path.join(pi_bare, "agent", f))
               for f in (os.path.join("agents", "settings.json"), "models.json"))
    settings = json.load(open(os.path.join(pi_bare, "agent", "agents", "settings.json"), encoding="utf-8"))
    models = json.load(open(os.path.join(pi_bare, "agent", "models.json"), encoding="utf-8"))
    check(same and settings == {"builtInEnabled": True, "maxConcurrent": 4}
          and models["providers"]["trial"] == {"baseUrl": "http://model host:8000/v1", "api": "openai-completions",
                                                "apiKey": "$OPENAI_API_KEY", "models": [{"id": "small-model"}]},
          f"Pi: both arms get the same agents/settings.json and models.json: {settings} {models}")
    check(os.path.isfile(os.path.join(pi_sys, "agent", "skills", "atomic-decompose", "scripts", "decompose.py"))
          and not os.path.exists(os.path.join(pi_bare, "agent", "skills"))
          and not os.path.exists(os.path.join(pi_sys, "workspace", ".cursor")), "Pi: the skill is in the system arm's agent folder only")
    t.prepare("pi", "t1", "bare", 2, out, subagents=0, base_url="http://h", model="m", tasks_dir=tasks, skill_dir=skill, home=home,
              say=said_p.append)
    settings = json.load(open(os.path.join(out, "pi", "t1", "bare-2-1", "agent", "agents", "settings.json"), encoding="utf-8"))
    check(settings == {"builtInEnabled": False}, f"--subagents 0 turns the sub-agent tool off: {settings}")
    # dry run
    before = sorted(files for files in os.walk(out))
    code, said, err = trial_cli("prepare", "--pair", "cursor", "--task", "t1", "--arm", "system", "--n", "2", "--out", out,
                                "--tasks", tasks, "--skill", skill, "--home", home, "--one-pass", "always", "--dry-run")
    check(code == 0 and sorted(files for files in os.walk(out)) == before and "would copy" in said and "would run install cursor" in said
          and "Write the things." in said, f"prepare --dry-run prints what it would do and writes nothing: {err[:200]}")


def test_trial_prepare_refusals():
    t = trial_module()
    tasks = os.path.join(TMP, "tasks-refuse")
    make_task(tasks, "tuning", "t1")
    skill = fake_skill("refuse-skill")
    out = os.path.join(TMP, "out refuse")
    common = ("--task", "t1", "--n", "1", "--out", out, "--tasks", tasks, "--skill", skill)
    for rel in t.INSTALLED:
        home = home_folder("refuse-" + rel.split("/")[0].strip("."))
        os.makedirs(os.path.join(home, *rel.split("/")))
        for arm in ("system", "bare"):
            err = trial_refused("installed", "prepare", "--pair", "cursor", "--arm", arm, *common, "--home", home)
            check(rel.replace("/", os.sep) in err, f"the refusal names the installed copy {rel}: {err[:200]}")
    home = home_folder("refuse-hooks")
    write(os.path.join(home, ".cursor", "hooks.json"), json.dumps({"version": 1, "hooks": {
        "stop": [{"command": '"/usr/bin/python3" "/home/x/.agents/skills/atomic-decompose/scripts/decompose.py" hook --harness cursor --event stop'}]}}))
    for arm in ("system", "bare"):
        err = trial_refused("installed", "prepare", "--pair", "pi", "--arm", arm, *common, "--home", home, "--subagents", "2",
                            "--base-url", "http://h", "--model", "m")
        check("hooks.json" in err and "--remove" in err, f"our hook entry in the user's hooks.json is refused: {err[:200]}")
    write(os.path.join(home, ".cursor", "hooks.json"), json.dumps({"version": 1, "hooks": {"stop": [{"command": "echo theirs"}]}}))
    code, _, err = trial_cli("prepare", "--pair", "cursor", "--arm", "bare", *common, "--home", home)
    check(code == 0, f"another tool's hook entry is not ours: {err[:200]}")
    trial_refused("exists", "prepare", "--pair", "cursor", "--arm", "bare", *common, "--home", home)
    code, _, _ = trial_cli("prepare", "--pair", "cursor", "--arm", "bare", *common, "--home", home, "--attempt", "2")
    check(code == 0, "the next attempt is a new trial folder")
    trial_refused("usage", "prepare", "--pair", "pi", "--arm", "bare", *common, "--home", home, "--base-url", "http://h", "--model", "m")
    trial_refused("usage", "prepare", "--pair", "pi", "--arm", "system", *common, "--home", home, "--subagents", "33",
                  "--base-url", "http://h", "--model", "m", "--one-pass", "always")
    trial_refused("usage", "prepare", "--pair", "cursor", "--arm", "bare", *common, "--home", home, "--one-pass", "always")
    trial_refused("task", "prepare", "--pair", "cursor", "--task", "nope", "--arm", "bare", "--n", "1", "--out", out, "--tasks", tasks,
                  "--skill", skill, "--home", home)
    write(os.path.join(skill, "scripts", "decompose.py"), "import sys\nsys.exit('install broke')\n")
    err = trial_refused("install", "prepare", "--pair", "cursor", "--arm", "system", *common, "--home", home, "--n", "2")
    check("install broke" in err and not os.path.exists(os.path.join(out, "cursor", "t1", "system-2-1")),
          f"a failed install is refused and the half-made trial is removed: {err[:200]}")


def observe_lines(*events):
    lines = []
    for i, (event, more) in enumerate(events):
        lines.append(json.dumps({"at": f"2026-12-18T10:{i:02d}:00Z", "event": event, "conversation_id": "c1",
                                 "parent_agent_id": None, "model": "enterprise-model", "cursor_version": "3.35.4", **more}))
    return "\n".join(lines) + "\n"


def test_trial_collect_cursor():
    t = trial_module()
    tasks = os.path.join(TMP, "tasks-collect")
    make_task(tasks, "tuning", "t1")
    skill = fake_skill("collect-skill")
    home = home_folder("collect")
    out = os.path.join(TMP, "out collect")
    tok = lambda i, o: {"tokens": {"input": i, "output": o, "cache_read": 0, "cache_write": 0}}  # noqa: E731
    # the system arm: a run started and ended, tokens on the stop events, a sub-agent seen
    trial, _ = cursor_prepare(t, tasks, skill, home, out, "system", one_pass="size")
    write(os.path.join(trial, "observe.jsonl"), observe_lines(("start", {}), ("subagent", {"parent_agent_id": "c1"}),
                                                              ("stop", tok(100, 10)), ("compact", {}), ("stop", tok(50, 5))) + "{torn\n")
    write(os.path.join(trial, "workspace", ".atomic-decompose", "run-1", "state.json"), json.dumps({"status": "ended"}))
    pre = json.load(open(os.path.join(trial, "prepare.json"), encoding="utf-8"))
    check(pre["engine_version"] == "9.9.9" and "commit" in pre, f"prepare records the engine version and commit of the copy: {pre}")
    # the repository moves between prepare and collect, as it can while the owner runs the task by hand
    write(os.path.join(skill, "scripts", "decompose.py"), read(os.path.join(skill, "scripts", "decompose.py")).replace('"9.9.9"', '"10.0.0"'))
    said = []
    t.collect("cursor", "t1", "system", 1, out, dry_run=True, say=said.append)
    check(not os.path.exists(os.path.join(trial, "trial.json")) and "would write" in "\n".join(said), "collect --dry-run writes nothing")
    rec = t.collect("cursor", "t1", "system", 1, out, say=said.append)
    on_disk = json.load(open(os.path.join(trial, "trial.json"), encoding="utf-8"))
    check(on_disk == rec and rec["seconds"] == 240.0 and rec["started"] == "2026-12-18T10:00:00Z" and rec["ended"] == "2026-12-18T10:04:00Z",
          f"seconds run from the first start to the last stop: {rec['seconds']}")
    check(rec["tokens"] == 165 and rec["tokens_note"] == "whether sub-agents' tokens are counted was not seen",
          f"tokens are input plus output summed over the stop entries, with the DD-15 note where a sub-agent was seen: {rec['tokens']} {rec['tokens_note']}")
    check(rec["model"] == "enterprise-model" and rec["model_version"] == "enterprise-model" and rec["harness"] == "cursor"
          and rec["harness_version"] == "3.35.4" and rec["engine_version"] == "9.9.9" and rec["image"] is None,
          f"DM-12 holds model, harness and versions, the engine's as it was when the copy was made: {rec}")
    check(rec["one_pass"] is False and rec["ended_with_report"] is True and rec["cut_off"] is False and rec["left_out"] is None
          and rec["interrupt"] is False and rec["interrupted_at"] is None and rec["settings"] == {"one_pass": "size", "subagents": None}
          and {"pair": "cursor", "task": "t1", "arm": "system", "n": 1, "attempt": 1} == {k: rec[k] for k in ("pair", "task", "arm", "n", "attempt")},
          f"the run's flags and identity: {rec}")
    check(rec["commit"] is None, f"a skill copied from outside a git checkout has commit null: {rec['commit']}")
    trial_refused("collected", "collect", "--pair", "cursor", "--task", "t1", "--arm", "system", "--n", "1", "--out", out)
    # the bare arm: no tokens, no sub-agent, no compaction; --cut-off
    trial, _ = cursor_prepare(t, tasks, skill, home, out, "bare")
    write(os.path.join(trial, "observe.jsonl"), observe_lines(("start", {}), ("stop", {"tokens": None})))
    rec = t.collect("cursor", "t1", "bare", 1, out, cut_off=True, say=said.append)
    check(rec["tokens"] is None and rec["tokens_note"] == "not available from Cursor" and rec["one_pass"] is True
          and rec["ended_with_report"] is None and rec["cut_off"] is True and rec["left_out"] is None and rec["seconds"] == 60.0,
          f"no token fields: null with the note; --cut-off: cut_off true and left_out null: {rec}")
    # both notes at once, under each value of the constant
    events = [json.loads(l) for l in observe_lines(("start", {}), ("subagent", {}), ("stop", {"tokens": None})).splitlines()]
    for value, note in ((None, "not available from Cursor; whether sub-agents' tokens are counted was not seen"),
                        (False, "not available from Cursor; tokens leave sub-agents out"), (True, "not available from Cursor")):
        t.CURSOR_STOP_COUNTS_SUBAGENTS = value
        check(t.measure(events)["tokens_note"] == note, f"the sub-agent note under {value}: {t.measure(events)['tokens_note']}")
    t.CURSOR_STOP_COUNTS_SUBAGENTS = None
    check(t.measure([json.loads(l) for l in observe_lines(("start", {}), ("stop", {"tokens": None})).splitlines()])["tokens_note"]
          == "not available from Cursor", "no sub-agent note where no subagent entry is in the file")
    # --left-out, with no observations at all; and a system run that started no run
    t.prepare("cursor", "t1", "bare", 2, out, tasks_dir=tasks, skill_dir=skill, home=home, say=said.append)
    trial_refused("no-observe", "collect", "--pair", "cursor", "--task", "t1", "--arm", "bare", "--n", "2", "--out", out)
    code, _, err = trial_cli("collect", "--pair", "cursor", "--task", "t1", "--arm", "bare", "--n", "2", "--out", out,
                             "--left-out", "the web could not be reached")
    rec = json.load(open(os.path.join(out, "cursor", "t1", "bare-2-1", "trial.json"), encoding="utf-8"))
    check(code == 0 and rec["left_out"] == "the web could not be reached" and rec["seconds"] is None and rec["tokens"] is None,
          f"--left-out records the reason, with nothing measured: {err[:200]} {rec}")
    t.prepare("cursor", "t1", "system", 2, out, one_pass="direct", tasks_dir=tasks, skill_dir=skill, home=home, say=said.append)
    write(os.path.join(out, "cursor", "t1", "system-2-1", "observe.jsonl"), observe_lines(("start", {}), ("stop", tok(1, 1))))
    rec = t.collect("cursor", "t1", "system", 2, out, say=said.append)
    check(rec["one_pass"] is True and rec["ended_with_report"] is None and rec["tokens"] == 2,
          f"a system run in which no run was started: one_pass true and ended_with_report null: {rec}")
    trial_refused("no-trial", "collect", "--pair", "cursor", "--task", "t1", "--arm", "system", "--n", "2", "--out", out, "--attempt", "7")
    t.prepare("cursor", "t1", "system", 2, out, attempt=2, one_pass="direct", tasks_dir=tasks, skill_dir=skill, home=home, say=said.append)
    trial_refused("usage", "collect", "--pair", "cursor", "--task", "t1", "--arm", "system", "--n", "2", "--out", out, "--attempt", "2",
                  "--left-out", " ")
    # the commit of the skill's own repository, when the trial copied the real skill
    if subprocess.run(["git", "-C", SKILL, "rev-parse", "HEAD"], capture_output=True).returncode == 0:
        got = t.skill_commit(SKILL)
        check(re.fullmatch(r"[0-9a-f]{40}(-dirty)?", got or ""), f"commit is the skill repository's HEAD, -dirty when it differs: {got}")


def test_trial_observer():
    out = os.path.join(TMP, "out observe", "observe.jsonl")
    os.makedirs(os.path.dirname(out))
    observer = os.path.join(TRIAL_DIR, "observe.py")

    def feed(text):
        p = subprocess.run([sys.executable, observer, out], capture_output=True, text=True, encoding="utf-8", input=text)
        return p.returncode, p.stdout.strip()

    base = {"conversation_id": "c1", "generation_id": "g", "model": "m", "cursor_version": "3.35.4", "workspace_roots": [],
            "transcript_path": "/t.jsonl"}
    for name, more in (("sessionStart", {}), ("stop", {"status": "completed", "loop_count": 0, "input_tokens": 10, "output_tokens": 2,
                                                         "cache_read_tokens": 8, "cache_write_tokens": 0}),
                       ("preCompact", {"trigger": "auto"}), ("subagentStart", {"subagent_id": "s1", "parent_agent_id": "c1"}),
                       ("stop", {"status": "completed"})):
        code, answer = feed(json.dumps({**base, "hook_event_name": name, **more}))
        check(code == 0 and answer == "{}", f"the observer answers {{}} to {name}: {code} {answer!r}")
    lines = [json.loads(l) for l in read(out).splitlines()]
    check([l["event"] for l in lines] == ["start", "stop", "compact", "subagent", "stop"]
          and lines[1]["tokens"] == {"input": 10, "output": 2, "cache_read": 8, "cache_write": 0} and lines[4]["tokens"] is None
          and "tokens" not in lines[0] and lines[3]["parent_agent_id"] == "c1" and lines[0]["parent_agent_id"] is None
          and all(l["conversation_id"] == "c1" and l["at"].endswith("Z") and l["cursor_version"] == "3.35.4" for l in lines),
          f"each event appends one DM-14 line: {lines}")
    for garbage in ("not json", "[1, 2]", ""):
        code, answer = feed(garbage)
        check(code == 0 and answer == "{}", f"fed {garbage!r} the observer still answers {{}} and exits 0: {code} {answer!r}")
    p = subprocess.run([sys.executable, observer], capture_output=True, text=True, encoding="utf-8", input="{}")
    check(p.returncode == 0 and p.stdout.strip() == "{}" and len(read(out).splitlines()) == 5,
          "with no file argument it still answers {} and writes nothing")


class FakeDocker:
    """A stand-in for the container engine (`trial.py run --image` with `docker=`): records every call, answers Pi Web's
    routes from a table and plays one list of stream lines per event stream. Nothing is started. A stream item that is
    callable runs instead of being read, so a test can write the cut file or the store at that moment."""

    def __init__(self, t, images=(), streams=(), fail=(), sessions=None, stats=None, compacted=(), broken=()):
        self.t, self.calls, self.alive = t, [], []
        self.images = dict(images)  # name -> id
        self.streams = [list(s) for s in streams]
        self.fail = set(fail)  # the first two arguments of a call that fails
        self.broken = set(broken)  # (method, path) of a request whose exec fails, as when Pi Web is not up
        self.sessions = sessions if sessions is not None else [{"id": "s1", "path": "/s/s1.jsonl"}]
        self.stats = stats if stats is not None else {"s1": (100, 10)}
        self.compacted = set(compacted)  # session ids whose file holds a compaction entry
        self.prompts, self.made, self.workspace, self.agent = [], 0, None, None

    def __call__(self, *args, stream=False, input=None, timeout=600):
        self.calls.append(args)
        done = lambda code=0, out="", err="": subprocess.CompletedProcess(args, code, out, err)  # noqa: E731
        if args[:2] in self.fail:
            return done(1, "", "fake: that step fails")
        if stream:
            return self.play(self.streams.pop(0) if self.streams else [])
        if args[:2] == ("image", "inspect"):
            return done(0, self.images[args[-1]] + "\n") if args[-1] in self.images else done(1, "", "No such image")
        if args[0] == "network":
            return done()
        if args[0] == "run":
            if "--rm" in args:  # the probe, or `python3 --version`
                return done(0, "Python 3.11.2\n" if args[-1] == "--version" else "model answers\nwiki answers\nsealed yes\n")
            for i, a in enumerate(args):
                if a == "-v":
                    host, guest = args[i + 1].replace(":ro", "").rsplit(":", 1)
                    if guest == self.t.WORK:
                        self.workspace = host
                    if guest == self.t.AGENT:
                        self.agent = host
            self.alive.append(args[args.index("--name") + 1])
            return done(0, "cid\n")
        if args[0] == "rm":
            if args[-1] in self.alive:
                self.alive.remove(args[-1])
            return done()
        if args[0] == "cp":
            if ":" in args[1] and not args[1][1:3] == ":\\":  # out of the container: a session file
                sid = os.path.basename(args[1]).split(".")[0]
                lines = [json.dumps({"type": "session", "id": sid})] + ([json.dumps({"type": "compaction"})] if sid in self.compacted else [])
                write(args[2], "\n".join(lines) + "\n")
            return done()
        if args[0] == "exec":
            if self.t.HTTP in args:
                return self.http(args[-3], args[-2], input)
            if "install" in args:
                write(os.path.join(self.agent, "extensions", "atomic-decompose.loaded"), "2026-12-18T10:00:00Z\n")
            if args[-2:] == ("cat", "/app/package.json"):
                return done(0, '{"version": "0.22.2"}')
            if args[-1].endswith("pi-coding-agent/package.json"):
                return done(0, '{"version": "1.10.0"}')
            return done()
        return done(1, "", f"fake: unknown call {args}")

    def play(self, items):
        for item in items:
            if callable(item):
                item(self)
            else:
                yield item

    def http(self, method, path, body):
        def answer(status, data):
            return subprocess.CompletedProcess(None, 0, f"{status}\n{json.dumps(data)}", "")
        sent = json.loads(body) if body else {}
        if (method, path) in self.broken:
            return subprocess.CompletedProcess(None, 1, "", "urllib.error.URLError: connection refused")
        if (method, path) == ("GET", "/api/sessions"):
            return answer(200, {"sessions": self.sessions})
        if (method, path) == ("POST", "/api/agent/new"):
            self.made += 1
            return answer(200, {"success": True, "sessionId": f"s{self.made}",
                                "model": {"provider": sent.get("provider"), "modelId": sent.get("modelId")}})
        if method == "POST" and path.startswith("/api/agent/"):
            self.prompts.append(sent.get("message"))
            return answer(200, {"success": True})
        if method == "GET" and path.startswith("/api/sessions/"):
            sid = path.split("/")[3].split("?")[0]
            if sid not in self.stats:
                return answer(500, {"error": "fake: no such session"})
            i, o = self.stats[sid]
            return answer(200, {"sessionId": sid, "filePath": f"/s/{sid}.jsonl",
                                "stats": {"tokens": {"input": i, "output": o, "cacheRead": 0, "cacheWrite": 0, "total": i + o}}})
        return answer(404, {"error": "fake: no such route"})

    def of(self, *head):
        return [c for c in self.calls if c[:len(head)] == head]

    def boxes(self):
        """The `run -d` calls that started a Pi container (not the gate's)."""
        return [c for c in self.of("run", "-d", "--name") if c[3].startswith("adt-pi-")]


def store_at(workspace, states, status="running", kinds=None):
    """Write a DM-3 state and a DM-2 plan of one run under the workspace's store; `states` maps part id to state."""
    run = os.path.join(workspace, ".atomic-decompose", "run-1")
    kinds = kinds or {k: "do" for k in states}
    write(os.path.join(run, "plan.json"), json.dumps({"parts": [{"id": k, "kind": v} for k, v in kinds.items()]}))
    write(os.path.join(run, "state.json"), json.dumps({"status": status, "parts": {k: {"state": v} for k, v in states.items()}}))


EV = lambda kind, **more: json.dumps({"type": kind, **more})  # noqa: E731
PI_OPTIONS = dict(subagents=2, base_url="http://model.local:8000/v1", model="small-model", wiki_url="http://wiki.local:8080")


def pi_setup(name, kind="code"):
    t = trial_module()
    tasks = os.path.join(TMP, f"tasks-{name}")
    make_task(tasks, "tuning", "t1", kind=kind)
    return t, dict(tasks_dir=tasks, skill_dir=fake_skill(f"{name}-skill"), home=home_folder(name)), os.path.join(TMP, f"out {name}")


def with_key(fn):
    """Run `fn` with a made-up key in the environment, as `run` needs, and put the environment back."""
    before = os.environ.get("OPENAI_API_KEY")
    os.environ["OPENAI_API_KEY"] = "sk-made-up-secret-value"
    try:
        return fn()
    finally:
        if before is None:
            del os.environ["OPENAI_API_KEY"]
        else:
            os.environ["OPENAI_API_KEY"] = before


def no_secret_under(folder, calls):
    """The key's value is in no file under the folder and in no recorded engine call."""
    files = [os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs]
    leaked = [f for f in files if "sk-made-up-secret-value" in read(f)] + [c for c in calls if "sk-made-up-secret-value" in " ".join(map(str, c))]
    check(not leaked, f"the key's value is written nowhere and passed to the engine by name alone: {leaked[:3]}")


def test_trial_seal_and_unseal():
    t = trial_module()
    fake = FakeDocker(t)
    net, gate = t.seal("x", "img", "http://model.local:8000/v1", "http://wiki.local:8080", docker=fake)
    create = fake.of("network", "create")[0]
    check("--internal" in create and net in create, f"the sealed network is made with --internal (DD-18): {create}")
    run = fake.of("run")[0]
    forwards = [a for a in run if re.match(r"\d+=", a)]
    check(forwards == ["8001=model.local:8000,http", "8002=wiki.local:8080"] and t.FORWARD in run and "img" in run,
          f"the gate forwards exactly two things, the model host and the Wikipedia copy: {forwards}")
    check(fake.of("network", "connect")[0][-3:] == ("gate", net, gate), "the gate joins the net under the alias `gate`")
    t.unseal(net, gate, docker=fake)
    check(fake.calls[-2:] == [("rm", "-f", gate), ("network", "rm", net)], f"unseal removes the gate, then the net: {fake.calls[-2:]}")
    fake = FakeDocker(t, fail=[("network", "connect")])
    try:
        t.seal("x", "img", "http://model.local:8000/v1", "http://wiki.local:8080", docker=fake)
        check(False, "a seal step that fails is refused")
    except t.Refusal as e:
        check(e.code == "seal" and ("rm", "-f", "adt-gate-x") in fake.calls and ("network", "rm", "adt-net-x") in fake.calls,
              f"a seal step that fails is refused [{e.code}] and what was made is removed: {fake.calls[-2:]}")
    for bad in ("https://model.local/v1", "model.local:8000"):
        try:
            t.host_port(bad)
            check(False, f"{bad} is refused: the gate carries plain http")
        except t.Refusal as e:
            check(e.code == "usage", f"{bad} is refused: the gate carries plain http")


def test_trial_wait_settled():
    t = trial_module()
    ev = lambda kind, **more: {"type": kind, **more}  # noqa: E731
    check(t.wait_settled([ev("heartbeat"), None, ev("agent_settled", aborted=False)]) == "settled", "agent_settled settles the wait")
    seen = []
    events = [ev("agent_settled", aborted=False, subagentsActive=True), ev("heartbeat"), ev("agent_settled", aborted=False)]
    check(t.wait_settled(e for e in events if not seen.append(e)) == "settled" and len(seen) == 3,
          f"agent_settled with subagentsActive keeps waiting: {len(seen)} events read")
    check(t.wait_settled([ev("connected"), ev("heartbeat")]) == "closed" and t.wait_settled([ev("session_ended")]) == "closed",
          "a stream that ends, or session_ended, before the run settles is closed")
    cut = os.path.join(TMP, "wait", "cut")

    def arrive():
        write(cut, "now\n")
        return None
    check(t.wait_settled([ev("heartbeat"), arrive(), ev("heartbeat")], cut=cut) == "cut", "the cut file ends the wait as cut")
    flags = iter([False, False, True])
    check(t.wait_settled([None, None, None], watch=lambda: next(flags)) == "watched", "watch() ends the wait as watched")
    check(t.wait_settled(t.stream_events(iter(['{"type": "heartbeat"}', "not json", '{"type": "agent_settled", "aborted": false}']),
                                         tick=0.05)) == "settled", "stream_events parses the lines and skips a torn one")


def test_trial_run_pi():
    t, kw, out = pi_setup("run")
    # the bare arm: a compaction, a sub-agent session; every DM-12 field
    sessions = [{"id": "s1", "path": "/s/s1.jsonl"}, {"id": "sub", "path": "/s/sub.jsonl", "relation": {"kind": "subagent", "parentSessionId": "s1"}},
                {"id": "other", "path": "/s/other.jsonl"}]
    fake = FakeDocker(t, images={"pi-py:1": "sha256:abc"}, streams=[[EV("connected"), EV("heartbeat"), EV("agent_settled", aborted=False)]],
                      sessions=sessions, stats={"s1": (100, 10), "sub": (20, 2), "other": (1000, 1000)}, compacted=["s1"])
    said = []
    rec = with_key(lambda: t.run("pi", "t1", "bare", 1, out, image="pi-py:1", docker=fake, say=said.append, tick=0.05, **PI_OPTIONS, **kw))
    trial = os.path.join(out, "pi", "t1", "bare-1-1")
    on_disk = json.load(open(os.path.join(trial, "trial.json"), encoding="utf-8"))
    check(on_disk == rec and set(rec) == set(t.dm12({})), f"run writes trial.json with every DM-12 field: {sorted(set(t.dm12({})) ^ set(rec))}")
    check(rec["tokens"] == 132 and rec["tokens_note"] is None, f"tokens are input + output over the run's session and its sub-agents: {rec['tokens']}")
    check(rec["image"] == "sha256:abc" and rec["harness"] == "pi-web" and rec["harness_version"] == "0.22.2 (pi 1.10.0)"
          and rec["model"] == "small-model" and rec["model_version"] == "small-model" and rec["engine_version"] == "9.9.9",
          f"the image id, harness and versions: {rec}")
    check(rec["one_pass"] is False and rec["ended_with_report"] is None and rec["cut_off"] is False and rec["left_out"] is None
          and rec["interrupt"] is False and rec["started"] and rec["ended"] and rec["seconds"] is not None and rec["seconds"] >= 0,
          f"a compaction makes one_pass false; the bare arm has no report: {rec}")
    check(sorted(os.listdir(os.path.join(trial, "transcript"))) == ["s1.jsonl", "sub.jsonl"], "the session files of run and sub-agents are copied")
    check(fake.prompts == [json.load(open(os.path.join(trial, "prepare.json"), encoding="utf-8"))["prompt"]], "the task text is the one prompt")
    start = fake.boxes()[0]
    check(start[3] == "adt-pi-t1-bare-1-1-%d" % os.getpid(), f"the container is named after the trial: {start[3]}")
    env = [start[i + 1] for i, a in enumerate(start) if a == "-e"]
    check(set(env) == {"PI_CODING_AGENT_DIR=/agent", "PI_OFFLINE=1", "PI_WEB_IDLE_TIMEOUT_MS=0", "WIKI_URL=http://gate:8002", "OPENAI_API_KEY"}
          and "--network" in start and "sleep" in start, f"the container's environment, the key by name: {env}")
    check(any(c[:2] == ("cp", t.WIKI) and c[2].endswith(":/usr/local/bin/wiki") for c in fake.calls), "wiki.py goes in as the command `wiki`")
    check(not any("install" in c for c in fake.of("exec")), "the bare arm runs no install")
    sealed = json.load(open(os.path.join(trial, "models.sealed.json"), encoding="utf-8"))
    check(sealed["providers"]["trial"]["baseUrl"] == "http://gate:8001/v1" and sealed["providers"]["trial"]["models"] == [{"id": "small-model"}]
          and any(a.endswith("models.sealed.json:/agent/models.json:ro") for a in start),
          f"inside the net the model is reached through the gate: {sealed}")
    check(not fake.alive and ("network", "rm", start[5]) in fake.calls, f"container and net are removed: {fake.alive}")
    no_secret_under(trial, fake.calls)
    # the system arm: install pi runs before Pi Web, the store shows a run that ended
    fake = FakeDocker(t, images={"pi-py:1": "sha256:abc"}, streams=[[
        EV("connected"), lambda f: store_at(f.workspace, {"a": "done"}, status="ended"), EV("agent_settled", aborted=False)]])
    rec = with_key(lambda: t.run("pi", "t1", "system", 1, out, image="pi-py:1", one_pass="size", docker=fake, say=said.append, tick=0.05,
                                 **PI_OPTIONS, **kw))
    order = [c for c in fake.of("exec") if "install" in c or "bin/pi-web.js" in c]
    check(len(order) == 2 and order[0][-4:] == ("install", "pi", "--agent-dir", "/agent") and "bin/pi-web.js" in order[1]
          and "/agent/skills/atomic-decompose/scripts/decompose.py" in order[0],
          f"the system arm runs the copied engine's `install pi --agent-dir` before Pi Web starts: {order}")
    check(rec["one_pass"] is False and rec["ended_with_report"] is True and rec["tokens"] == 110 and rec["settings"] == {"one_pass": "size", "subagents": 2},
          f"a run was started and ended with a report: {rec}")
    # the stream closes before the run settles: left out as a harness failure, with what was saved
    fake = FakeDocker(t, images={"pi-py:1": "sha256:abc"}, streams=[[EV("connected"), EV("heartbeat")]])
    rec = with_key(lambda: t.run("pi", "t1", "bare", 2, out, image="pi-py:1", docker=fake, say=said.append, tick=0.05, **PI_OPTIONS, **kw))
    check(rec["left_out"].startswith("harness failed") and rec["tokens"] == 110 and rec["started"] and not fake.alive,
          f"a stream that closes first leaves the run out as a harness failure, with its tokens saved: {rec}")
    # a request fails: still left out, container and net removed
    fake = FakeDocker(t, images={"pi-py:1": "sha256:abc"}, streams=[[EV("connected"), EV("agent_settled", aborted=False)]], stats={})
    rec = with_key(lambda: t.run("pi", "t1", "bare", 1, out, attempt=2, image="pi-py:1", docker=fake, say=said.append, tick=0.05, **PI_OPTIONS, **kw))
    check(rec["left_out"].startswith("harness failed") and rec["tokens"] is None and not fake.alive and fake.of("network", "rm"),
          f"a failed request leaves the run out; container and net are removed: {rec['left_out']} {fake.alive}")
    fake = FakeDocker(t, images={"pi-py:1": "sha256:abc"}, broken=[("POST", "/api/agent/new")])
    rec = with_key(lambda: t.run("pi", "t1", "bare", 1, out, attempt=3, image="pi-py:1", docker=fake, say=said.append, tick=0.05, **PI_OPTIONS, **kw))
    check(rec["left_out"].startswith("harness failed") and not fake.alive and fake.of("network", "rm"),
          f"a request that cannot be made leaves the run out; container and net are removed: {rec['left_out']}")
    # the cut file
    def cut_it(f):
        t.cut("pi", "t1", "bare", 1, out, attempt=4, say=said.append)
    fake = FakeDocker(t, images={"pi-py:1": "sha256:abc"}, streams=[[EV("connected"), cut_it, EV("heartbeat"), EV("heartbeat")]])
    rec = with_key(lambda: t.run("pi", "t1", "bare", 1, out, attempt=4, image="pi-py:1", docker=fake, say=said.append, tick=0.05, **PI_OPTIONS, **kw))
    check(rec["cut_off"] is True and rec["left_out"] is None and rec["tokens"] == 110 and not fake.alive,
          f"the cut file ends the container; cut_off true, left_out null, what the run left collected: {rec}")
    trial_refused("collected", "cut", "--pair", "pi", "--task", "t1", "--arm", "bare", "--n", "1", "--out", out, "--attempt", "4")
    trial_refused("no-trial", "cut", "--pair", "pi", "--task", "t1", "--arm", "bare", "--n", "1", "--out", out, "--attempt", "9")
    # refusals of a real run
    cli = ("run", "--pair", "pi", "--task", "t1", "--arm", "bare", "--n", "1", "--out", out, "--attempt", "5", "--subagents", "2",
           "--base-url", PI_OPTIONS["base_url"], "--model", "small-model", "--tasks", kw["tasks_dir"], "--skill", kw["skill_dir"],
           "--home", kw["home"])
    err = with_key(lambda: trial_refused("no-image", *cli, "--wiki-url", PI_OPTIONS["wiki_url"]))
    check("--image" in err and "Dockerfile.pi-python" in err, f"a Pi run without --image is refused: {err[:200]}")
    before = os.environ.pop("OPENAI_API_KEY", None)
    try:
        trial_refused("key", *cli, "--wiki-url", PI_OPTIONS["wiki_url"], "--image", "x")
    finally:
        if before is not None:
            os.environ["OPENAI_API_KEY"] = before
    try:
        with_key(lambda: t.run("pi", "t1", "bare", 1, out, attempt=5, image="not-here:1", docker=FakeDocker(t), **PI_OPTIONS, **kw))
        check(False, "an image the machine does not hold is refused")
    except t.Refusal as e:
        check(e.code == "image-missing" and "not-here:1" in str(e), f"an image the machine does not hold is refused [{e.code}]: {e}")
    err = trial_refused("usage", "run", "--pair", "cursor", "--task", "t1", "--arm", "bare", "--n", "1", "--out", out, "--wiki-url", "http://w")
    check("prepare" in err and "collect" in err, f"`run --pair cursor` is refused naming prepare and collect: {err[:200]}")
    trial_refused("usage", *cli, "--image", "x")  # no --wiki-url
    check(not os.path.exists(os.path.join(out, "pi", "t1", "bare-1-5")), "a refused run makes no trial folder")


def test_trial_run_dry_run():
    t, kw, out = pi_setup("dry", kind="research")
    cli = lambda arm, *more: trial_cli("run", "--pair", "pi", "--task", "t1", "--arm", arm, "--n", "1", "--out", out, "--subagents", "2",  # noqa: E731
                                       "--base-url", PI_OPTIONS["base_url"], "--model", "small-model", "--wiki-url", PI_OPTIONS["wiki_url"],
                                       "--tasks", kw["tasks_dir"], "--skill", kw["skill_dir"], "--home", kw["home"], "--dry-run", *more)
    said = {}
    for arm in ("system", "bare"):
        code, said[arm], err = cli(arm)
        check(code == 0 and "image (none: give --image): missing" in said[arm] and said[arm].count("not made") == len(t.CHECKS),
              f"run --dry-run without --image does not refuse: it reports the image missing and the checks not made: {code} {err[:200]}")
    prompt = lambda s: s.split("Prompt:\n---\n", 1)[1]  # noqa: E731
    check(prompt(said["system"]) == prompt(said["bare"]) and "wiki" in prompt(said["system"]), "both arms print the same prompt, naming wiki")
    check(not os.path.exists(out), "a dry run makes no trial folder")
    said = []
    seen = t.run("pi", "t1", "system", 1, out, image="not-held:1", dry_run=True, docker=FakeDocker(t), say=said.append, **PI_OPTIONS, **kw)
    check(all(v == "not made" for v in seen.values()) and "missing on this machine" in "\n".join(said) and not os.path.exists(out),
          f"an image the machine does not hold: reported, checks not made, no trial: {seen}")
    fake = FakeDocker(t, images={"pi-py:1": "sha256:abc"})
    seen = t.run("pi", "t1", "system", 1, out, image="pi-py:1", dry_run=True, docker=fake, say=said.append, **PI_OPTIONS, **kw)
    check(seen["python in the image"].startswith("yes") and seen["model host through the gate"] == "answers"
          and seen["Wikipedia copy through the gate"] == "answers" and seen["sealed, no way out"] == "yes"
          and seen["Pi Web routes"].startswith("answer") and seen["new session's model"] == "'small-model', as --model"
          and seen["Pi hook loaded"].startswith("yes"), f"with the image held, the dry run reports each API-12 check: {seen}")
    check(not os.path.exists(out) and not fake.alive and fake.of("network", "rm") and not fake.prompts,
          "the dry run makes no trial, sends no prompt, and removes container and net")
    seen = t.run("pi", "t1", "bare", 1, out, image="pi-py:1", dry_run=True, docker=FakeDocker(t, images={"pi-py:1": "x"}), say=said.append,
                 **PI_OPTIONS, **kw)
    check(seen["Pi hook loaded"] == "not asked in the bare arm", f"the bare arm has no hook to load: {seen['Pi hook loaded']}")


def test_trial_should_interrupt():
    t = trial_module()
    plan = {"parts": [{"id": "a", "kind": "do"}, {"id": "b", "kind": "do"}, {"id": "s", "kind": "split"}, {"id": "q", "kind": "ask"}]}
    state = lambda **parts: {"status": "running", "parts": {k: {"state": v} for k, v in parts.items()}}  # noqa: E731
    check(t.should_interrupt(state(a="pending", b="pending"), plan) is False, "nothing running: no")
    check(t.should_interrupt(state(a="running", b="pending"), plan) is False, "one running, none finished: no")
    check(t.should_interrupt(state(a="reported", b="running"), plan) is True, "one reported and another running: yes")
    check(t.should_interrupt(state(a="done", b="running"), plan) is True, "one done and another running: yes")
    check(t.should_interrupt(state(a="done", b="failed"), plan) is False, "one done and another failed: no")
    check(t.should_interrupt(state(s="done", b="running"), plan) is False and t.should_interrupt(state(a="done", q="running"), plan) is False,
          "a split or ask part does not count on either side")
    check(t.should_interrupt(None, None) is False and t.should_interrupt(state(a="done", b="running"), None) is False,
          "no state or no plan: no")


def test_trial_interrupt_pi():
    t, kw, out = pi_setup("interrupt")
    said = []
    moment = lambda f: store_at(f.workspace, {"a": "done", "b": "running"})  # noqa: E731
    fake = FakeDocker(t, images={"pi-py:1": "sha256:abc"}, stats={"s1": (100, 10), "s2": (30, 3)},
                      streams=[[EV("connected"), moment, EV("heartbeat"), EV("heartbeat")], [EV("connected"), EV("agent_settled", aborted=False)]])
    rec = with_key(lambda: t.interrupt("pi", "t1", out, image="pi-py:1", docker=fake, say=said.append, tick=0.05, **PI_OPTIONS, **kw))
    trial = os.path.join(out, "pi", "t1", "interrupt-1")
    check(os.path.isfile(os.path.join(trial, "trial.json")) and os.path.isfile(os.path.join(trial, "state-at-kill.json")),
          f"the interruption test lives in interrupt-<attempt> with the state copied at the kill: {os.listdir(trial)}")
    check(json.load(open(os.path.join(trial, "state-at-kill.json"), encoding="utf-8"))["parts"]["b"]["state"] == "running", "the copy is the state at that moment")
    check(rec["interrupt"] is True and rec["interrupted_at"] and rec["left_out"] is None and rec["arm"] == "system" and rec["n"] == 1
          and rec["settings"]["one_pass"] == "always" and rec["tokens"] == 143, f"interrupt true, interrupted_at set, one_pass always, tokens of both: {rec}")
    config = json.load(open(os.path.join(trial, "workspace", ".atomic-decompose", "config.json"), encoding="utf-8"))
    check(config["one_pass"] == "always", f"the store's config says one_pass always: {config}")
    starts = fake.boxes()
    mounts = lambda c: sorted(c[i + 1] for i, a in enumerate(c) if a == "-v")  # noqa: E731
    check(len(starts) == 2 and mounts(starts[0]) == mounts(starts[1]) and starts[0][3] != starts[1][3],
          f"a second container is started on the same workspace and agent folder: {[c[3] for c in starts]}")
    rm = [i for i, c in enumerate(fake.calls) if c[:2] == ("rm", "-f") and c[2] == starts[0][3]]
    second = fake.calls.index(starts[1])
    check(rm and rm[0] < second, "the first container is ended before the second starts")
    check(fake.prompts == [fake.prompts[0]] * 2 and fake.made == 2, "the same text goes to a new session")
    check(sum("install" in c for c in fake.of("exec")) == 1, "install pi runs once: the agent folder already holds the hook")
    check(not fake.alive, "both containers are gone")
    no_secret_under(trial, fake.calls)
    # the run settles first
    fake = FakeDocker(t, images={"pi-py:1": "sha256:abc"}, streams=[[EV("connected"), EV("agent_settled", aborted=False)]])
    said = []
    rec = with_key(lambda: t.interrupt("pi", "t1", out, attempt=2, image="pi-py:1", docker=fake, say=said.append, tick=0.05, **PI_OPTIONS, **kw))
    check(rec["interrupted_at"] is None and rec["left_out"] == t.NOT_INTERRUPTED and rec["interrupt"] is True and len(fake.boxes()) == 1
          and not os.path.exists(os.path.join(out, "pi", "t1", "interrupt-2", "state-at-kill.json")),
          f"a run that settles first ends nothing and is written with the left_out note: {rec}")
    check("--attempt 3" in "\n".join(said) and "interrupt --pair pi --task t1" in "\n".join(said), f"and the next attempt's command is printed: {said[-1]}")
    # refusals
    make_task(kw["tasks_dir"], "judged", "j1")
    try:
        with_key(lambda: t.interrupt("pi", "j1", out, image="pi-py:1", docker=fake, **PI_OPTIONS, **kw))
        check(False, "a judged task is refused")
    except t.Refusal as e:
        check(e.code == "judged" and "FR-7" in str(e), f"a judged task is refused [{e.code}]: {e}")
    code, _, err = trial_cli("interrupt", "--pair", "pi", "--task", "t1", "--out", out, "--one-pass", "always", "--dry-run")
    check(code == 2 and "--one-pass" in err, f"interrupt takes no --one-pass: it writes always itself: {err[:200]}")


def test_trial_interrupt_cursor():
    t, kw, out = pi_setup("interrupt-cursor")
    tasks = kw["tasks_dir"]
    ws = os.path.join(tasks, "tuning", "t1", "workspace")
    store_at(ws, {"a": "reported", "b": "running"})  # the moment is there as soon as the copy is made
    trial = os.path.join(out, "cursor", "t1", "interrupt-1")
    asked = []

    def owner(prompt):
        asked.append(prompt)
        for _ in range(200):  # the owner's Enter comes after the copy
            if os.path.isfile(os.path.join(trial, "state-at-kill.json")):
                break
            time.sleep(0.05)
        write(os.path.join(trial, "observe.jsonl"), observe_lines(("start", {}), ("stop", {"tokens": {"input": 5, "output": 1}})))
        return ""
    said = []
    rec = t.interrupt("cursor", "t1", out, ask=owner, say=said.append, tick=0.05, tasks_dir=tasks, skill_dir=kw["skill_dir"], home=kw["home"])
    text = "\n".join(said)
    check(rec["interrupt"] is True and rec["interrupted_at"] and rec["left_out"] is None and rec["tokens"] == 6 and rec["harness"] == "cursor"
          and rec["arm"] == "system" and rec["settings"]["one_pass"] == "always", f"the Cursor interruption test's record: {rec}")
    check(os.path.isfile(os.path.join(trial, "state-at-kill.json")) and len(asked) == 1 and "Close the Cursor app" in text
          and "same text" in text, f"the state is copied and the owner told to close the app and paste the same text: {text[-300:]}")
    check(read(os.path.join(trial, "workspace", ".cursor", "skills", "atomic-decompose", "scripts", "decompose.py.args")).startswith("install cursor"),
          "the trial is prepared as `prepare` does for the Cursor system arm")
    # the chat rests first
    shutil.rmtree(os.path.join(ws, ".atomic-decompose"))
    rec = t.interrupt("cursor", "t1", out, attempt=2, ask=lambda _: "", say=said.append, tick=0.05, tasks_dir=tasks, skill_dir=kw["skill_dir"],
                      home=kw["home"])
    check(rec["left_out"] == t.NOT_INTERRUPTED and rec["interrupted_at"] is None and "--attempt 3" in said[-1],
          f"the owner's Enter before the moment: left out with the note, next attempt printed: {rec['left_out']} {said[-1]}")


def test_trial_pi_files():
    text = read(os.path.join(TRIAL_DIR, "pi-event-log.ts"))
    check("export default function" in text and "pi.on(" in text and "pi-event-log.jsonl" in text
          and all(e in text for e in ("agent_before_settle", "session_start", "session_before_compact", "tool_result")),
          "pi-event-log.ts is a Pi extension that logs the events the hook needs")
    check(not re.search(r"return\s*[{\"']", text) and "TR-1" in text and text.count("catch") >= 2,
          "it returns nothing to Pi and swallows its own errors")
    docker = read(os.path.join(TRIAL_DIR, "Dockerfile.pi-python"))
    lines = [l.strip() for l in docker.replace("\\\n", " ").splitlines() if l.strip() and not l.startswith("#")]
    check(lines[0] == "ARG BASE" and lines[1] == "FROM ${BASE}" and any("python3" in l and l.startswith("RUN") for l in lines),
          f"Dockerfile.pi-python takes the base as ARG BASE and installs python3: {lines[:3]}")
    check(not any(l.startswith(("ENTRYPOINT", "CMD")) for l in lines) and [l for l in lines if l.startswith("USER")] == ["USER root", "USER node"]
          and "DD-28" in docker and "docker build" in docker,
          f"it keeps the base's entrypoint and user, switching to root for apt alone, and says how to build: {lines}")


# ------------------------------------------------------------------ the skill's text

def test_skill_md():
    skill = read(os.path.join(SKILL, "SKILL.md"))
    script = read(SCRIPT)
    version = re.search(r'^VERSION = "([^"]+)"', script, re.M).group(1)
    check(re.search(rf"^  version: {re.escape(version)}$", skill, re.M), "SKILL.md and the script carry the same version")
    names = set(re.findall(r'^  decompose\.py (\w+)', script, re.M))
    used = set(re.findall(r"\bad (\w+)", skill))
    check(names == {"start", "next", "done", "status", "plan", "score"} and used == names,
          f"SKILL.md names every command of the script and no other: {sorted(used ^ names)}")
    code, out, _ = ad("--help")
    check(code == 0 and all(n in out for n in names), "--help lists the commands")
    # Everything the model can be told to read, as one total: SKILL.md and whatever lies beside it. 0.7.5 kept
    # SKILL.md small by moving 65,000 characters into reference files. Raising this needs the owner's word.
    total = sum(len(read(os.path.join(folder, f))) for folder, _, files in os.walk(SKILL) for f in files if f.endswith(".md"))
    check(total <= 10000, f"all the skill's reading is at most 10,000 characters ({total})")
    block = re.search(r"```json\n(.*?)```", skill, re.S).group(1).replace('"..."', '"g"')
    root = workspace("example")
    code, _, err = ad("start", "--root", root, "--plan", plan_file(root, json.loads(block)["nodes"]))
    check(code == 0, f"the plan in SKILL.md is one the script accepts: {err[:300]}")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    if _failed:
        sys.exit(f"selftest: {len(_failed)} check(s) failed")
    print("selftest: all checks passed")
