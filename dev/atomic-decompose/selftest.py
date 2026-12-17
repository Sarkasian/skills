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
