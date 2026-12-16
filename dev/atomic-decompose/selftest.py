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


def start(root, nodes, **top):
    code, out, err = ad("start", "--root", root, "--plan", plan_file(root, nodes, **top))
    check(code == 0 and out.startswith("STARTED "), f"start accepts the plan: {err[:300]}")
    return out.splitlines()[0].split(" ", 1)[1]


def action(out):
    return " ".join(out.splitlines()[0].split()[:3]) if out else ""


def respond(task, i, result="Done.", unexpected="none", needs="none", follow="none"):
    write(os.path.join(task, "responses", f"{i}.md"),
          f"## Result\n{result}\n## Evidence\nmod.py\n## Not as expected\n{unexpected}\n## Needs\n{needs}\n## Follow up\n{follow}\n")


def do(root, task, i, word=None):
    """Do node i as an agent would: the work, the response, `done`."""
    with open(os.path.join(root, "mod.py"), "a", encoding="utf-8") as f:
        f.write(f"# {word or 'w' + i}\n")
    respond(task, i)
    return ad("done", i, "--task", task)


def finish(task):
    """`next` when no node is left: the review, the word that the plan stands, then the report."""
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION review (1", f"with no node left, next asks for a review before the report: {out[:120]}")
    ad("plan", "--stands", "--task", task)
    return ad("next", "--task", task)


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
        "exactly one of `check_cmd` ": [node("1", check=["a point"], check_cmd="true")],
        "used twice": [node("1"), node("1")],
        "not a node of the plan": [node("1", depends=["9"])],
        "in a circle": [node("1", depends=["2"]), node("2", depends=["1"])],
        "unknown key `chek`": [dict(node("1"), chek="x")],
        "kind `split` is not in this version": [node("1", kind="split")],
        "`goal` is missing": [{"id": "1", "title": "t", "check_cmd": "true"}],
        "`depends` must be a list": [node("1", depends="2")],
    }
    for words, nodes in bad.items():
        err = refused("plan_invalid", 2, "start", "--root", root, "--plan", plan_file(root, nodes))
        check(words.strip() in err, f"a plan with {words!r} is refused in those words: {err[:300]}")
    err = refused("plan_invalid", 2, "start", "--root", root, "--plan", plan_file(root, [{"id": "1"}, node("2", depends=["3"])]))
    check(err.count("\n  - ") >= 4, f"every problem of a plan is named at once: {err}")
    write(os.path.join(TMP, "plans", "broken.json"), '{"question": ')
    err = refused("plan_invalid", 2, "start", "--root", root, "--plan", os.path.join(TMP, "plans", "broken.json"))
    check("not valid JSON" in err, "a file that is not JSON is named as such")
    refused("usage", 2, "start", "--root", os.path.join(TMP, "nowhere"), "--plan", plan_file(root, [node("1")]))
    check(not os.path.exists(os.path.join(root, ".atomic-decompose")), "a refused start leaves nothing behind")
    task = start(root, [{"id": 1, "title": "t", "goal": "g", "check_cmd": has("w1")}, node("2", depends=[1])])
    check(json.load(open(os.path.join(task, "plan.json")))["nodes"][1]["depends"] == ["1"], "a number as an id is taken as its string")
    check(os.path.isdir(os.path.join(task, "responses")), "start makes the folder the responses go in")
    refused("task_exists", 2, "start", "--root", root, "--plan", plan_file(root, [node("1")]), "--name", os.path.basename(task))


# ------------------------------------------------------------------ a flat plan runs to its report

def test_a_flat_plan_runs_to_the_report():
    root = workspace("flat")
    task = start(root, [node("1", files=["mod.py"], assumes=["mod.py exists"]),
                        node("2", "Part: reading", check=["names the word"], skill="reading-skill"),
                        node("3", depends=["1", "2"])])
    before = tree(root)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 1", f"next hands out the first node: {out[:80]}")
    for words in ("Is mod.py complete?", "Put w1 into mod.py.", "1. mod.py exists", "- mod.py", has("w1"), "## Result",
                  "## Not as expected", os.path.join(task, "responses", "1.md"), "done 1 --task", "try 1 of 2"):
        check(words in out, f"the brief holds {words!r}")
    check(read(os.path.join(task, "briefs", "1.md")).strip() in out, "the brief is kept in the task folder")
    refused("not_ready", 2, "done", "2", "--task", task)
    refused("not_ready", 2, "done", "9", "--task", task)
    err = refused("response_invalid", 2, "done", "1", "--task", task)
    check("## Needs" in err, "done without a response names the four headings")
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
    check(code == 0 and out.startswith("DONE 1 (1 of 3"), f"done passes when the check passes: {out}")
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
    code, out, _ = finish(task)
    check(action(out) == "ACTION report" and "The word is w2." in out and "Nothing." in out,
          f"with no node left, next prints the report with every result: {out[:200]}")
    check(read(os.path.join(task, "report.md")).strip() in out, "the report is kept in the task folder")
    events = [json.loads(line)["event"] for line in read(os.path.join(task, "log.jsonl")).splitlines()]
    check(events.count("node_done") == 3 and events.count("check_failed") == 1 and events[0] == "started" and events[-1] == "report",
          f"the log holds one line per event: {events}")
    with open(os.path.join(root, "mod.py"), encoding="utf-8") as f:
        ours = f.read().count("# w")
    check(ours == 2 and tree(root) != before, "the test's own edits are the only change to the workspace")


def test_the_script_changes_no_workspace_file():
    root = workspace("untouched")
    task = start(root, [node("1"), node("2")])
    before = tree(root)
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
    check(re.search(r"1 +done +Part: a thing - Done\.", out) and re.search(r"2 +running .*try 1 of 2", out),
          "status shows each node's state and the first line of a result")
    code, out, _ = ad("next", cwd=root)
    check(action(out) == "ACTION do 2" and "handed out before" in out, "next gives the running node again, not a new one")
    do(root, task, "2")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 3", "and the work goes on from there")
    refused("no_task", 2, "status", cwd=TMP)
    start(root, [node("1")])  # a second task in the same workspace
    err = refused("no_task", 2, "status", cwd=root)
    check(task in err, "with several tasks, the command asks which and lists them")


# ------------------------------------------------------------------ a node that fails twice

def test_two_failed_checks_lead_to_a_changed_plan():
    root = workspace("fails")
    task = start(root, [node("1"), node("2", depends=["1"]), node("3")])
    ad("next", "--task", task)
    respond(task, "1")
    refused("check_failed", 1, "done", "1", "--task", task)
    err = refused("check_failed", 1, "done", "1", "--task", task)
    check("try 2 of 2" in err and "the plan has to change" in err, f"the second failure says the plan has to change: {err[-300:]}")
    refused("not_ready", 2, "done", "1", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION reassess 1" and "split it" in out and os.path.join(task, "logs", "1-2.log") in out,
          f"next asks for a changed plan before any other node: {out[:200]}")
    code, out, _ = ad("plan", "--task", task)
    check("nothing was changed" in out, "plan with an unchanged file says so")
    plan = json.load(open(os.path.join(task, "plan.json")))
    plan["nodes"] = [node("1a"), node("1b", depends=["1a"]), node("2", depends=["1b"]), node("3")]
    write(os.path.join(task, "plan.json"), json.dumps(plan))
    code, out, _ = ad("plan", "--task", task)
    check(code == 0 and "node 1 removed" in out and "node 1a added" in out and "node 2 changed" in out, f"the split is applied: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 1a" and "try 1 of 2" in out, "and the new nodes are handed out with their own tries")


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
    check(action(out) == "ACTION report" and "given up after 2 failed checks" in out and "needs node 2" in out,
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

def test_what_a_node_reports_is_shown_until_the_plan_is_looked_at():
    root = workspace("reports")
    task = start(root, [node("1"), node("2")])
    ad("next", "--task", task)
    with open(os.path.join(root, "mod.py"), "a", encoding="utf-8") as f:
        f.write("# w1\n")
    respond(task, "1", unexpected="mod.py has a second copy in old/.", needs="Which copy is live?")
    code, out, _ = ad("done", "1", "--task", task)
    check(code == 0 and "reports something under Not as expected and Needs" in out, f"done says what the response reports: {out}")
    code, out, _ = ad("status", "--task", task)
    check("node 1, not as expected: mod.py has a second copy" in out and "node 1, needs: Which copy" in out, "status shows it")
    ad("plan", "--stands", "--task", task)
    code, out, _ = ad("status", "--task", task)
    check("second copy" not in out, "plan --stands says the plan was looked at, and it is shown no more")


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
    check("its goal, check and `from` cannot change" in err, "a done node's goal cannot change")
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
    check(action(out) == "ACTION report" and "- node 2" in out.split("Checks that were changed")[1],
          "the report names the node whose check was changed")
    plan["nodes"].append(node("5"))
    write(path, json.dumps(plan))
    ad("plan", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION do 5", "after the report, new nodes carry the task on")


def test_the_whole_is_reviewed_before_the_report():
    root = workspace("review")
    task = start(root, [node("1")], question="Is every part there?")
    path = os.path.join(task, "plan.json")
    ad("next", "--task", task)
    with open(os.path.join(root, "mod.py"), "a", encoding="utf-8") as f:
        f.write("# w1\n")
    respond(task, "1", needs="Part two was never planned.")
    ad("done", "1", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION review (1" and "Is every part there?" in out and "node 1, needs: Part two" in out,
          f"with no node left, the review shows the question and what nodes reported: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION review (1" and not os.path.isfile(os.path.join(task, "report.md")),
          "asking again gives the review again, not the report")
    for i, later in (("2", "ACTION review (2"), ("3", "ACTION report")):
        plan = json.load(open(path))
        plan["nodes"].append(node(i))
        write(path, json.dumps(plan))
        ad("plan", "--task", task)
        code, out, _ = ad("next", "--task", task)
        check(action(out) == f"ACTION do {i}", f"work added at the review is handed out: {out[:80]}")
        do(root, task, i)
        code, out, _ = ad("next", "--task", task)
        check(action(out) == later, f"after the added node {i}: {later} ({out[:60]})")
    check("node 1, needs: Part two was never planned." in out, "the report keeps what a node reported, looked at or not")
    events = [json.loads(line)["event"] for line in read(os.path.join(task, "log.jsonl")).splitlines()]
    check(events.count("review") == 2, f"the plan grows by two reviews at most: {events}")


def test_a_follow_up_is_added_or_parked_before_the_plan_stands():
    root = workspace("follow")
    task = start(root, [node("1")])
    path = os.path.join(task, "plan.json")
    refused("plan_invalid", 2, "start", "--root", root, "--name", "x", "--plan", plan_file(root, [node("1", **{"from": ["F1"]})], "from.json"))
    ad("next", "--task", task)
    with open(os.path.join(root, "mod.py"), "a", encoding="utf-8") as f:
        f.write("# w1\n")
    respond(task, "1", follow="- The second file was never read.\n2. A nicer name for mod.py.\n")
    code, out, _ = ad("done", "1", "--task", task)
    check("2 follow-up(s) recorded (F1, F2)" in out and "the task ends when `next` prints `report`" in out,
          f"done records each line under Follow up, and says the task is not over: {out}")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION review (1" and "F1 (node 1): The second file was never read." in out
          and "F2 (node 1): A nicer name" in out and "5 or more" in out, f"the review lists the follow-ups and the threshold: {out}")
    err = refused("undecided", 2, "plan", "--stands", "--task", task)
    check("F1 (node 1)" in err and "park" in err, f"the plan cannot stand while a follow-up is undecided: {err}")
    refused("usage", 2, "park", "F2", "--score", "2", "--why", "no", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check('--score N --why "<why' in out and "plan --stands" not in out,
          f"the review prints the park command with score and reason left open, and not the command it would refuse: {out}")
    code, _, err = ad("park", "F2", "--score", "N", "--why", "<why the answer does not need it>", "--task", task)
    check(code == 2 and "invalid int value" in err, f"the park command as printed is not accepted: {err}")
    refused("usage", 2, "park", "F2", "--score", "2", "--why", "<why the answer does not need it>", "--task", task)
    refused("score_high", 2, "park", "F2", "--score", "5", "--why", "The answer does not need it.", "--task", task)
    refused("usage", 2, "park", "F9", "--score", "2", "--why", "The answer does not need it.", "--task", task)
    code, out, _ = ad("park", "F2", "--score", "2", "--why", "The name is fine as it is.", "--task", task)
    check(code == 0 and "1 follow-up(s) left" in out, f"a follow-up below the threshold is parked: {out}")
    plan = json.load(open(path))
    plan["nodes"].append(node("2", **{"from": ["F7"]}))
    write(path, json.dumps(plan))
    refused("plan_invalid", 2, "plan", "--task", task)
    plan["nodes"][-1]["from"] = ["F1"]
    write(path, json.dumps(plan))
    err = refused("plan_edited", 2, "plan", "--stands", "--task", task)
    code, out, _ = ad("plan", "--task", task)
    check(code == 0 and "node 2 added" in out, f"a node that names the follow-up takes it up: {out}")
    refused("usage", 2, "park", "F1", "--score", "2", "--why", "The answer does not need it.", "--task", task)
    ad("next", "--task", task)
    do(root, task, "2")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION review (2" and "nobody has decided" not in out, f"with every follow-up decided the review asks for none: {out}")
    code, out, _ = ad("plan", "--stands", "--task", task)
    check(code == 0, "and the plan can stand")
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION report" and "F2 (node 1): A nicer name for mod.py. [parked, score 2: The name is fine as it is.]" in out
          and "F1" not in out.split("## Follow-ups that were not taken up")[1], f"the report lists what was parked, not what was added: {out}")
    # the threshold rises a step with every five follow-ups added
    state_path = os.path.join(task, "state.json")
    state = json.load(open(state_path))
    state["followups"] += [{"id": f"F{k}", "node": "2", "text": "x"} for k in range(3, 9)]
    state["plan"]["nodes"][1]["from"] = [f"F{k}" for k in (1, 3, 4, 5, 6)]
    write(state_path, json.dumps(state))
    write(path, json.dumps(state["plan"]))
    refused("score_high", 2, "park", "F7", "--score", "6", "--why", "The answer does not need it.", "--task", task)
    code, out, _ = ad("park", "F7", "F8", "--score", "5", "--why", "The answer does not need it.", "--task", task)
    check(code == 0, f"after five additions the threshold is 6, and a 5 is parked: {out}")


def test_the_deliverable_is_finished_at_the_report():
    root = workspace("deliver")
    refused("plan_invalid", 2, "start", "--root", root, "--name", "x", "--plan", plan_file(root, [node("1")], "bad.json", deliverable=""))
    code, out, _ = ad("start", "--root", root, "--name", "none", "--plan", plan_file(root, [node("1")], "none.json"))
    check("names no `deliverable`" in out, f"start says when the plan names no deliverable: {out}")
    task = start(root, [node("1")], deliverable="out/report.md")
    code, out, _ = ad("next", "--task", task)
    check("`out/report.md` is finished last" in out, f"the brief says when the deliverable is finished: {out}")
    write(os.path.join(root, "out", "report.md"), "a draft")
    code, out, _ = do(root, task, "1")
    check("which is when `out/report.md` is finished" in out, f"done on the last node names the deliverable: {out}")
    code, out, _ = ad("next", "--task", task)
    check("`out/report.md` has 7 bytes now. That is a draft" in out, f"the review says the file is a draft: {out}")
    ad("plan", "--stands", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION report" and "Last step: write the final `out/report.md` now" in out
          and "The draft in it has 7 bytes" in out, f"the report hands out the deliverable as the last step: {out[:400]}")
    code, out, _ = ad("next", "--task", task)
    check("Last step" in out and "FINISHED" not in out, "asked again with the file untouched, the report still asks for it")
    write(os.path.join(root, "out", "report.md"), "the final report")
    code, out, _ = ad("next", "--task", task)
    check("the task is FINISHED" in out, f"once the file was written after the report, the task is finished: {out[:200]}")
    refused("plan_invalid", 2, "start", "--root", root, "--name", "y", "--plan",
            plan_file(root, [node("1")], "own.json", deliverable=".atomic-decompose/x/report.md"))


def test_a_follow_up_counts_only_while_its_node_can_finish():
    root = workspace("lost")
    task = start(root, [node("1")])
    path = os.path.join(task, "plan.json")
    ad("next", "--task", task)
    with open(os.path.join(root, "mod.py"), "a", encoding="utf-8") as f:
        f.write("# w1\n")
    respond(task, "1", follow="Look at the other file.")
    ad("done", "1", "--task", task)
    plan = json.load(open(path))
    plan["nodes"][0]["from"] = ["F1"]
    write(path, json.dumps(plan))
    err = refused("plan_invalid", 2, "plan", "--task", task)
    check("was in the plan before" in err, f"a node of the first plan cannot take a follow-up up: {err}")
    plan["nodes"][0].pop("from")
    plan["nodes"].append(node("2", **{"from": ["F1"]}))
    write(path, json.dumps(plan))
    ad("plan", "--task", task)
    ad("next", "--task", task)
    for _ in range(2):  # node 2 fails its check twice
        respond(task, "2")
        ad("done", "2", "--task", task)
    ad("plan", "--stands", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check(action(out) == "ACTION review (1" and "F1 (node 1): Look at the other file." in out,
          f"a follow-up whose node was given up is undecided again: {out}")
    ad("park", "F1", "--score", "3", "--why", "Node 2 could not be done.", "--task", task)
    ad("plan", "--stands", "--task", task)
    code, out, _ = ad("next", "--task", task)
    check("F1 (node 1): Look at the other file. [parked, score 3" in out, f"and the report lists it: {out}")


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
    task = start(root, nodes, context="Use has.py to look into files.")
    code, out, _ = ad("next", "--many", "3", "--task", task)
    check(action(out) == "ACTION delegate (3" and all(os.path.join(task, "briefs", f"{i}.md") in out for i in "135")
          and "briefs/2.md" not in out.replace(os.sep, "/") and "next --many 3" in out,
          f"up to three nodes that share no file and need no open node are handed out: {out}")
    text = read(os.path.join(task, "briefs", "3.md"))
    check("Use has.py to look into files." in text and "That ends your work." in text, f"a sub-agent's brief carries the context and its end: {text}")
    code, out, _ = ad("next", "--many", "3", "--task", task)
    check(out.count("handed out before and not finished") == 3, "asked again, the same three are out")
    import concurrent.futures
    with open(os.path.join(root, "mod.py"), "a", encoding="utf-8") as f:
        f.write("# w1 w3 w5\n")
    for i in "135":
        respond(task, i, follow=f"A thing node {i} saw.")
    with concurrent.futures.ThreadPoolExecutor(3) as pool:  # three sub-agents finish at the same moment
        got = list(pool.map(lambda i: ad("done", i, "--task", task), "135"))
    check(all(code == 0 and "say that it is done and stop" in out and "Now run" not in out for code, out, _ in got),
          f"done in a sub-agent ends its work and sends it nowhere: {got}")
    state = json.load(open(os.path.join(task, "state.json")))
    check(sorted(f["id"] for f in state["followups"]) == ["F1", "F2", "F3"] and not os.path.exists(os.path.join(task, "lock"))
          and all(state["nodes"][i]["state"] == "done" for i in "135"), f"three results at once are all kept: {state['followups']}")
    code, out, _ = ad("next", "--many", "3", "--task", task)
    check(action(out) == "ACTION delegate (2" and "briefs/2.md" in out.replace(os.sep, "/") and "briefs/4.md" in out.replace(os.sep, "/"),
          f"then the nodes that waited: {out}")
    for i in "24":
        do(root, task, i)
    code, out, _ = ad("next", "--many", "3", "--task", task)
    check(action(out) == "ACTION review (1", f"with no node left, --many gives the review: {out[:80]}")
    refused("usage", 2, "next", "--many", "-1", "--task", task)


# ------------------------------------------------------------------ the skill's text

def test_skill_md():
    skill = read(os.path.join(SKILL, "SKILL.md"))
    script = read(SCRIPT)
    version = re.search(r'^VERSION = "([^"]+)"', script, re.M).group(1)
    check(re.search(rf"^  version: {re.escape(version)}$", skill, re.M), "SKILL.md and the script carry the same version")
    names = set(re.findall(r'^  decompose\.py (\w+)', script, re.M))
    used = set(re.findall(r"\bad (\w+)", skill))
    check(names == {"start", "next", "done", "status", "plan", "park"} and used == names,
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
