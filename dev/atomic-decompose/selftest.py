#!/usr/bin/env python3
"""Runnable check: `python3 selftest.py` exits 0 when every assertion holds.

Standard library only, plus `git`. Runs `skills/atomic-decompose/scripts/decompose.py` in-process against
temporary git repositories with HOME and the user config folder (XDG_CONFIG_HOME, APPDATA) pointed into a
temporary folder and AD_MAX_PARALLEL cleared, and `report.py` beside this file on sample evaluation runs and
weekly records.
"""
from __future__ import annotations

import atexit
import contextlib
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from unittest import mock

sys.dont_write_bytecode = True  # the tests import the skill's scripts; leave no __pycache__ beside them
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "skills", "atomic-decompose", "scripts"))
import ad.commands  # noqa: E402
import ad.common  # noqa: E402
import ad.state  # noqa: E402
import decompose as dc  # noqa: E402

C = ad.common

TMP = tempfile.mkdtemp(prefix="ad-selftest-")
os.environ["HOME"] = TMP
# the user config path reads these before HOME, and the machine's own max_parallel must not reach the tests
os.environ["XDG_CONFIG_HOME"] = os.path.join(TMP, ".config")
os.environ["APPDATA"] = os.path.join(TMP, "AppData")
os.environ.pop(C.ENV_MAX_PARALLEL, None)
for k, v in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
             "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_NOSYSTEM": "1"}.items():
    os.environ[k] = v
PY = f'"{sys.executable}"'  # the interpreter running this file: `python3` may be missing or another one (Windows)
TEST = f"{PY} -m unittest -q"
_failed = []


@atexit.register
def _cleanup():
    if _failed:
        print(f"the test folders are kept for a look: {TMP}", file=sys.stderr)
    else:
        if os.name == "nt":  # git's object files are read-only, and Windows does not delete a read-only file
            for folder, _, files in os.walk(TMP):
                for f in files:
                    with contextlib.suppress(OSError):
                        os.chmod(os.path.join(folder, f), 0o600)
        shutil.rmtree(TMP, ignore_errors=True)  # only the folder mkdtemp made above


def check(cond, msg):
    if not cond:
        _failed.append(msg)
        print(f"FAIL {msg}", file=sys.stderr)
        sys.exit(1)


def run(*args, code=0):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = dc.main([str(a) for a in args])
    check(rc == code, f"{' '.join(map(str, args))} exited {rc}, expected {code}\n{err.getvalue()}")
    text = out.getvalue().strip()
    return (json.loads(text) if text else None), err.getvalue()


def refused(code, exit_code, *args):
    _, err = run(*args, code=exit_code)
    m = re.match(r"ERROR \[(\w+)\] ", err)
    check(m and m.group(1) == code, f"{args[0]} expected {code}, got: {err}")
    return err


def real(path):
    """The path as the script prints it. The script resolves --root, and the temp folder the tests work in can be
    reached through a symlink (/var on macOS) or under a short name (RUNNER~1 on Windows)."""
    return os.path.realpath(path)


def can_symlink():
    """False where this account may not make a symlink: Windows without Developer Mode or administrator rights."""
    try:
        os.symlink(TMP, os.path.join(TMP, "symlink-probe"))
    except OSError:
        return False
    os.remove(os.path.join(TMP, "symlink-probe"))
    return True


def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout


_n = [0]


def repo(files=None):
    """A git repo with a passing unittest suite in mod.py / test_mod.py."""
    _n[0] += 1
    root = os.path.join(TMP, f"repo{_n[0]}")
    os.makedirs(root)
    files = files or {"mod.py": "def base():\n    return 1\n",
                      "test_mod.py": "import unittest\nimport mod\n\n\nclass Base(unittest.TestCase):\n"
                                     "    def test_base(self):\n        self.assertEqual(mod.base(), 1)\n",
                      "other.py": "X = 1\n", "README.md": "# r\n"}
    for name, text in files.items():
        os.makedirs(os.path.dirname(os.path.join(root, name)) or root, exist_ok=True)
        with open(os.path.join(root, name), "w") as f:
            f.write(text)
    sh(root, "git", "init", "-q")
    sh(root, "git", "add", ".")
    sh(root, "git", "commit", "-qm", "base")
    return root


def item(title, files, covers="R1", **kw):
    return {"title": title, "goal": f"do {title}", "covers": [covers], "files": files,
            "check_cmd": [TEST] if files else [], **kw}


def plan_file(items, requirements=("r1",), questions=(), check_cmd=(TEST,), name=None):
    _n[0] += 1
    path = os.path.join(TMP, name or f"plan{_n[0]}.json")
    with open(path, "w") as f:
        json.dump({"question": "Is it done?", "requirements": list(requirements), "questions": list(questions),
                   "check_cmd": list(check_cmd), "items": items}, f)
    return path


def start(root, items, *extra, **kw):
    # a test that starts a second task in one repository means a task of its own: `--separate` (0.7.2)
    again = ["--separate"] if os.path.isdir(os.path.join(root, C.TASK_DIR)) and "--separate" not in extra else []
    out, _ = run("start", "--root", root, "--statement", "do it", "--plan", plan_file(items, **kw), *extra, *again)
    return out["task_dir"], out


def state(t):
    with open(os.path.join(t, "state.json"), encoding="utf-8", errors="surrogateescape") as f:  # as the script reads it
        return json.load(f)


def it(t, i):
    return next(x for x in state(t)["items"] if x["id"] == i)


def events(t):
    with open(os.path.join(t, "record.jsonl")) as f:
        return [json.loads(line) for line in f]


def append(path, text):
    with open(path, "a") as f:
        f.write(text)


def add_test(root, name, body="self.assertTrue(True)"):
    append(os.path.join(root, "test_mod.py"), f"\n\nclass {name}(unittest.TestCase):\n    def test_it(self):\n"
                                              f"        {body}\n")


def log_subjects(root):
    return sh(root, "git", "log", "--format=%s").split("\n")[:-1]


# ---------------------------------------------------------------- plan

def test_plan_problems_all_at_once():
    root = repo()
    err = refused("plan_invalid", 2, "start", "--root", root, "--statement", "s", "--plan", plan_file(
        [{"title": "A", "files": ["mod.py"]}, {"title": "A", "goal": "g", "check": []},
         {"title": "C", "goal": "g", "files": ["/abs"], "check_cmd": "x", "covers": "R9", "depends": ["7"]}],
        requirements=("r1", "r2")))
    for text in ("needs a `goal`", "needs `check_cmd`", "title also used", "needs `check`", "must be a path",
                 "covers R9", "depends on 7", "R1 (r1): no item", "R2 (r2): no item"):
        check(text in err, f"[W2] start lists every plan problem at once: {text}\n{err}")
    check(not os.path.exists(os.path.join(root, C.TASK_DIR)) or not os.listdir(os.path.join(root, C.TASK_DIR)),
          "[W12] a refused start leaves no task folder")
    outside = ["/abs"] + (["C:x.py", "C:\\x.py"] if os.name == "nt" else [])  # a drive is a Windows notion
    problems = ad.plan.plan_problems

    def as_on_windows_313(st):  # there Python no longer calls `/abs` absolute: the check must not rest on isabs
        with mock.patch.object(os.path, "isabs", return_value=False):
            return problems(st)
    for f in outside:
        with mock.patch.object(ad.plan, "plan_problems", as_on_windows_313):
            err = refused("plan_invalid", 2, "start", "--root", root, "--statement", "s", "--plan",
                          plan_file([item("A", ["mod.py", f])]))
        check("must be a path inside the root" in err, f"[W2] a file outside the root is refused on every system: {f}")


def test_a_command_windows_cannot_find_is_a_broken_check():
    said = "'no-such-tool' is not recognized as an internal or external command,\noperable program or batch file."
    check(ad.checks.check_unrunnable("no-such-tool --x", 1, said) and ad.checks.check_unrunnable("run.bat", 9009, ""),
          "[W6] what cmd.exe says, or exits with, for a missing command is a broken check, not a failed one")
    check(ad.checks.check_unrunnable("tool", 1, "1 test failed") is None, "[W6] a plain failure is still a failure")


def test_plan_lenient_forms():
    root = repo()
    path = os.path.join(TMP, "dict-plan.json")
    with open(path, "w") as f:
        json.dump({"question": "q", "requirements": "one", "items": {"a": {
            "title": "A", "goal": "g", "covers": "R1", "files": "mod.py", "check_cmd": TEST, "returns": "x"}}}, f)
    out, _ = run("start", "--root", root, "--statement", "s", "--plan", path)
    check(out["action"] == "do_yourself" and it(out["task_dir"], "1")["files"] == ["mod.py"],
          "[W2] items as an object, strings for lists and unknown keys are accepted")


def test_cycle_and_dirty_files():
    root = repo()
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", plan_file(
        [item("A", ["mod.py"], depends=["2"]), item("B", ["other.py"], depends=["1"])]))
    check("cycle" in err, "[W2] a depends cycle is a plan problem")
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", plan_file(
        [{"title": "A", "goal": "g", "files": ["mod.py"], "check_cmd": ["python3", "-m", "unittest"]}]))
    check("whole in one string" in err, "[W2] a check command split into words is a plan problem")
    append(os.path.join(root, "mod.py"), "# wip\n")
    _, out = start(root, [item("A", ["mod.py"])])  # 0.6.0: no longer refused; the item is held back instead
    check(out["action"] == "stop" and "mod.py has uncommitted changes" in out["detail"] and not state(out["task_dir"])["runs"],
          "[W14] start hands out no item over a planned file with uncommitted changes")
    refused("files_not_found", 1, "start", "--root", TMP, "--statement", "s", "--plan", plan_file([item("A", ["mod.py"])]))
    name = os.path.basename(root)
    err = refused("nested_repo", 1, "start", "--root", os.path.dirname(repo()), "--statement", "s",
                  "--plan", plan_file([item("A", [f"{name}/other.py"])]))
    check(f"--root {real(root)}" in err, "[W2] start refuses a root above the repository and names the right one")
    out, _ = run("start", "--root", repo(), "--statement", "s", "--new-files", "--plan", plan_file([item("A", ["new.py"])]))
    check(out["action"] == "do_yourself", "[W2] --new-files allows a plan whose files are all new")


# ---------------------------------------------------------------- one run

def test_single_run_in_place():
    root = repo()
    append(os.path.join(root, "notes.txt"), "user wip\n")  # unplanned dirty file: never counted as the task's
    t, out = start(root, [item("Add a", ["mod.py", "test_mod.py"]), item("Add b", ["mod.py", "test_mod.py"])])
    check(out["action"] == "do_yourself" and out["items"] == ["1", "2"],
          "[W15] items sharing files form one run, done in the main session")
    brief = open(out["brief"]).read()
    # No length limit here (removed 14 December with the owner's agreement): the brief holds absolute paths, so
    # its length follows the temporary folder's name, and the limit failed on macOS for that alone.
    check("RESULT" not in brief and "CHECK" not in brief and "done 1" in brief,
          "[W7] the brief has no reply protocol and names each done command")
    check(not os.path.exists(os.path.join(t, "wt")), "[W15] one run needs no worktree")
    add_test(root, "A")
    err = refused("out_of_order", 1, "done", "2", "--task", t)
    check("item 1 comes before item 2" in err, "[W15] a brief's items are finished in order, by one executor")
    out, _ = run("done", "1", "--task", t)
    check(out["status"] == "done" and out["next"].startswith("next item: 2"), "[W6] done passes and names the next")
    check(log_subjects(root)[0] == "Add a", "[W14] done commits the item, titled after it")
    check("notes.txt" not in sh(root, "git", "show", "--name-only", "--format=", "HEAD"),
          "[W14] the commit holds only the item's files")
    refused("no_changes", 1, "done", "2", "--task", t)
    append(os.path.join(root, "other.py"), "Y = 2\n")
    add_test(root, "B")
    os.remove(os.path.join(root, "README.md"))
    err = refused("outside_files", 1, "done", "2", "--task", t)
    check("README.md" in err and "other.py" not in err and it(t, "2")["also_changed"] == ["other.py"],
          "[W5] done refuses a deletion outside the item's files, and takes a changed file that is no item's")
    sh(root, "git", "checkout", "README.md", "other.py")
    out, _ = run("done", "2", "--task", t)
    check(out["next"].startswith("every item"), "[W6] the last done says the brief is finished")
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and state(t)["status"] == "complete" and out["cost"]["done"] == 2,
          "[W15] next finishes the task when nothing is left")
    check("item 1 never changed mod.py" in out["unchanged"] and "item 2" in out["unchanged"],
          "[W6] next names the planned files an item never changed")
    check(open(os.path.join(root, "notes.txt")).read() == "user wip\n", "[W14] the user's own changes are kept")
    check({"engaged", "item_started", "item_done", "stopped"} <= {e["event"] for e in events(t)},
          "[W11] the run record has the report's events")


def test_check_failures_and_retry_limit():
    root = repo()
    t, _ = start(root, [item("Break", ["mod.py"]), item("Next", ["other.py"], depends=["1"]),
                        item("Free", ["mod.py"], check_cmd=["true"])])
    check([r["items"] for r in state(t)["runs"]] == [["1", "2", "3"]],
          "[W15] a dependant joins its dependency's run")
    append(os.path.join(root, "mod.py"), "def base():\n    return 2\n")
    for n in (1, 2):
        err = refused("check_failed", 1, "done", "1", "--task", t)
        check(f"try {n} of 3" in err and "AssertionError" in err, "[W6] a failed check shows the log tail and the try")
    err = refused("item_failed", 1, "done", "1", "--task", t)
    check("return 1" in open(os.path.join(root, "mod.py")).read(), "[W14] the third failure restores the files")
    check("return 2" in open(os.path.join(t, "patches", "1.patch")).read(), "[W14] the failed diff is kept")
    check(it(t, "2")["status"] == "failed" and "depends on item 1" in it(t, "2")["failure"],
          "[W6] work that needs a failed item fails with the reason")
    refused("not_running", 1, "done", "2", "--task", t)
    append(os.path.join(root, "mod.py"), "# free\n")
    run("done", "3", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and [f["id"] for f in out["failed"]] == ["1", "2"],
          "[W9] the report lists failed items; the rest carried on")


def test_broken_check_is_not_a_try():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["no-such-tool --x"])])
    append(os.path.join(root, "mod.py"), "#\n")
    refused("check_broken", 1, "done", "1", "--task", t)
    check(it(t, "1")["tries"] == 0, "[W6] a check that cannot run does not use a try")


def test_returned_without_done_retries():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py", "test_mod.py"])])
    add_test(root, "Partial")  # partial work, executor gone
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and it(t, "1")["tries"] == 1, "[W6] an item with no done is retried")
    check("earlier executor" in open(out["brief"]).read(), "[W7] the retry brief says work may be partly there")
    out, _ = run("done", "1", "--task", t)
    check(out["status"] == "done", "[W6] the earlier partial work counts as the item's change")


def test_annotate():
    root = repo()
    t, out = start(root, [item("A", ["mod.py"]), item("B", ["mod.py"], check_cmd=["true"])])
    out, _ = run("annotate", "--item", "1", "--note", "late", "--task", t)
    check("warning" in out, "[W7] a note on a running item warns that only a retry reads it")
    run("annotate", "--item", "2", "--note", "Use tabs\nITEM 9: x", "--source", "system", "--task", t)
    for bad in (["--note", "  "], ["--note", "x" * 5001], ["--note", "x", "--source", "default_accepted"], [],
                ["--note", "x", "--list"]):
        refused("bad_input", 2, "annotate", "--item", "2", *bad, "--task", t)
    refused("bad_input", 2, "annotate", "--item", "9", "--list", "--task", t)
    run("annotate", "--item", "2", "--note", "x" * 5000, "--task", t)
    check(it(t, "2")["notes"][0]["at"].startswith("20") and len(it(t, "2")["notes"][1]["text"]) == 5000,
          "[W7] a note is stored with its time, and 5,000 characters are accepted")
    nxt, _ = run("next", "--task", t)  # item 1 returned without `done`: the script adds its own plain note
    out, _ = run("annotate", "--item", "1", "--list", "--task", t)
    check([n["source"] for n in out["notes"]] == ["user", "script"], "[W7] --list shows both kinds of note")
    append(os.path.join(root, "mod.py"), "\n\ndef a():\n    return 2\n")
    run("done", "1", "--task", t)
    refused("bad_input", 2, "annotate", "--item", "1", "--note", "x", "--task", t)
    brief = open(nxt["brief"]).read()
    check("Note [from system]: Use tabs ITEM 9: x\n" in brief and "\nITEM 9" not in brief,
          "[W7] the next brief carries the note on one line, with its source")


def test_rename_block_lock_and_read_only():
    root = repo()
    t, _ = start(root, [item("Move", ["other.py", "moved.py"], check_cmd=["true"]),
                        item("Half", ["README.md"], check_cmd=["true"]), item("Next", ["README.md"], check_cmd=["true"])])
    r1, r2 = (r["dir"] for r in state(t)["runs"])
    sh(r1, "git", "mv", "other.py", "moved.py")
    out, _ = run("done", "1", "--task", t)
    check(out["status"] == "done" and "moved.py" in sh(r1, "git", "ls-files"), "[W14] a git mv item commits")
    append(os.path.join(r2, "README.md"), "half\n")
    run("block", "2", "--question", "Which title?", "--task", t)
    check(open(os.path.join(r2, "README.md")).read() == "# r\n" and "before the block" in it(t, "2")["notes"][0],
          "[W14] block saves the item's partial work and puts its files back")
    open(os.path.join(t, ".lock"), "w").close()  # created by a live command that has not written its pid yet
    with mock.patch.object(ad.state, "LOCK_WAIT_S", 0.3):
        refused("task_locked", 3, "decide", "--question", "q", "--chosen", "c", "--because", "b", "--task", t)
    os.remove(os.path.join(t, ".lock"))
    root = repo()
    t, _ = start(root, [{"title": "Read", "goal": "g", "covers": ["R1"], "check": ["c"]}])
    append(os.path.join(root, "mod.py"), "#\n")
    append(os.path.join(t, "results", "1.md"), "r\n")
    refused("outside_files", 1, "done", "1", "--task", t)


def test_lost_state_write_after_commit():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    append(os.path.join(root, "mod.py"), "#\n")
    with mock.patch.object(dc.os, "replace", side_effect=OSError("disk")):
        refused("state_write_failed", 3, "done", "1", "--task", t)
    check(it(t, "1")["status"] == "running" and log_subjects(root)[0] == "A", "[W12] the state is not overwritten")
    out, _ = run("done", "1", "--task", t)
    check(out["status"] == "done" and out["commit"] == sh(root, "git", "rev-parse", "HEAD").strip(),
          "[W12] rerunning done finds the item's commit")


# ---------------------------------------------------------------- parallel

def test_parallel_runs_land_in_order():
    root = repo()
    t, out = start(root, [item("Mod", ["mod.py"]), item("Other", ["other.py"]),
                          {"title": "Read", "goal": "summarise", "covers": ["R1"], "check": ["names both files"]}])
    check(out["action"] == "dispatch" and len(out["runs"]) == 3, "[W15] runs that share no file go out at once")
    runs = state(t)["runs"]
    check(runs[0]["worktree"] and runs[1]["worktree"] and runs[2]["worktree"] is None,
          "[W15] each writes run gets a worktree; a read-only run needs none")
    for r, name in ((runs[0], "mod.py"), (runs[1], "other.py")):
        append(os.path.join(r["dir"], name), "# change\n")
    run("done", "1", "--task", t)
    run("done", "2", "--task", t)
    refused("no_result", 1, "done", "3", "--task", t)
    os.makedirs(os.path.join(t, "results"), exist_ok=True)
    append(os.path.join(t, "results", "3.md"), "both files\n")
    run("done", "3", "--task", t)
    check(log_subjects(root)[0] == "base", "[W14] worktree commits stay off HEAD until next")
    out, _ = run("next", "--task", t)
    check(log_subjects(root)[:2] == ["Other", "Mod"], "[W14] next lands each run's commits in plan order")
    check(out["action"] == "review" and state(t)["review_state"] == "running",
          "[W6] two landed runs get one review")
    check(not os.path.exists(runs[0]["worktree"]), "[W15] a landed run's worktree is removed")
    check(it(t, "1")["commit"] == sh(root, "git", "rev-parse", "HEAD~1").strip(), "[W14] commits are remapped")
    append(os.path.join(t, "review.md"), "low mod.py:2 comment -> none\n")
    out, _ = run("next", "--task", t)
    check(out["action"] == "finish" and out["review"].endswith("review.md"), "[W6] the review result is handed back")
    check("requirement unmet or a result wrong" in out["next"] and "not items" in out["next"]
          and "one new item, titled `Fix <that item's title>`" in out["next"],
          f"[F3] the review's next asks for an item only for a finding that makes the result wrong, one per finished item: {out['next']}")
    out, _ = run("finish", "--task", t)
    check(out["status"] == "complete" and out["review"], "[W9] finish completes and names the review")


def test_delegated_run_is_reviewed():
    root = repo()
    t, out = start(root, [item("Add a", ["mod.py", "test_mod.py"])], "--mode", "delegate")
    check(out["action"] == "dispatch", "[W15] --mode delegate hands a single run to an executor")
    add_test(root, "A")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "review" and "has landed" in out["next"],
          "[W6] work an executor did is reviewed, and the user hears it has landed first")
    brief = open(os.path.join(t, "briefs", "r2-review.md")).read()
    check("never changed mod.py" in out["unchanged"] and "item 1 never changed mod.py" in brief,
          "[W6] the unchanged planned file is named to the coordinator and to the reviewer")


def test_merge_conflict_redoes_the_item():
    root = repo()
    t, out = start(root, [item("Mod", ["mod.py"]), item("Other", ["other.py"])])
    runs = state(t)["runs"]
    for r, (i, name) in zip(runs, (("1", "mod.py"), ("2", "other.py"))):
        append(os.path.join(r["dir"], name), "# change\n")
        run("done", i, "--task", t)
    append(os.path.join(root, "mod.py"), "# user edit\n")  # the user commits on the same lines meanwhile
    sh(root, "git", "commit", "-qam", "user")
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and out["items"] == ["1"] and "clashed in mod.py" in open(out["brief"]).read(),
          "[W5] a run that clashes with HEAD goes back to be redone on the current files")
    check(sh(root, "git", "status", "--porcelain", "--untracked-files=no") == "", "[W14] the failed pick is undone")
    check(runs[0]["branch"] in sh(root, "git", "branch"), "[W14] the clashing attempt stays on its branch")


def test_land_blocked_by_staged_change():
    root = repo()
    t, _ = start(root, [item("Mod", ["mod.py"]), item("Other", ["other.py"])])
    for r, (i, name) in zip(state(t)["runs"], (("1", "mod.py"), ("2", "other.py"))):
        append(os.path.join(r["dir"], name), "# change\n")
        run("done", i, "--task", t)
    append(os.path.join(root, "README.md"), "user\n")
    sh(root, "git", "add", "README.md")
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and out["condition"] == "land_blocked", "[W5] a staged user change stops landing")
    sh(root, "git", "reset", "-q")
    run("resume", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "review" and log_subjects(root)[:2] == ["Other", "Mod"], "[W5] resume clears it")


def test_worktree_leftovers_are_kept():
    root = repo()
    with open(os.path.join(root, ".gitignore"), "w") as f:
        f.write("local.cfg\n")
    sh(root, "git", "add", ".gitignore")  # 0.7.4: with an untracked file under the root no worktree is used
    sh(root, "git", "commit", "-qm", "ignore")
    append(os.path.join(root, "local.cfg"), "x\n")
    sees = "test -f local.cfg"
    if not can_symlink():
        # The script links ignored local files into a worktree. Where the account may not make a symlink it leaves
        # them out and says nothing, so this one check cannot hold here; the rest of the test still runs.
        print("NOTE [W15] not checked here: this account cannot make symlinks, so a worktree does not see "
              "ignored local files")
        sees = "true"
    t, _ = start(root, [item("Mod", ["mod.py"], check_cmd=[sees]), item("Other", ["other.py"])])
    r1, r2 = state(t)["runs"]
    append(os.path.join(r1["dir"], "mod.py"), "# change\n")
    append(os.path.join(r1["dir"], "helper.txt"), "made by 1\n")
    out, _ = run("done", "1", "--task", t)
    check(out["not_committed"] == ["helper.txt"], "[W15] a worktree sees ignored local files; strays are named")
    append(os.path.join(r2["dir"], "other.py"), "# half done\n")
    run("next", "--task", t)
    check(open(os.path.join(root, "helper.txt")).read() == "made by 1\n", "[W14] a worktree's stray file is kept")
    check("half done" in open(os.path.join(t, "patches", f"2-{r2['id']}.patch")).read()
          and "partial work" in " ".join(it(t, "2")["notes"]), "[W14] unfinished worktree work is saved as a patch")
    check(sh(root, "git", "status", "--porcelain", C.TASK_DIR) == "", "[W14] the task folder is git-ignored")


def test_task_checks_add_a_fix_item():
    root = repo()
    t, _ = start(root, [item("Mod", ["mod.py"], check_cmd=["true"])])
    append(os.path.join(root, "mod.py"), "def base():\n    return 3\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    fix = state(t)["items"][-1]
    check(out["action"] == "do_yourself" and fix["origin"] == "task_checks" and "mod.py" in fix["files"],
          "[W6] failing task checks after a run add a fix item over its files")
    t, _ = start(repo(), [item("Mod", ["mod.py"], check_cmd=["true"])], check_cmd=("false",))  # it prints nothing
    root, path = state(t)["root"], os.path.join(t, "plan.json")
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    run("next", "--task", t)
    for code in ("check_failed", "check_failed", "item_failed"):
        append(os.path.join(root, "mod.py"), "#\n")
        refused(code, 1, "done", "2", "--task", t)
    plan = json.load(open(path))
    plan["items"].append(item("C", ["README.md"], check_cmd=["true"]))
    with open(path, "w") as f:
        json.dump(plan, f)
    out, _ = run("plan", "--task", t)
    check(out["edited"] == [] and it(t, "2")["status"] == "failed" and it(t, "2")["goal"].endswith("\n"),
          "[W2] a fix item whose goal a plan file reads back stripped is no edit: it stays failed")


def test_delegate_single_run():
    root = repo()
    t, out = start(root, [item("A", ["mod.py"])], "--mode", "delegate")
    check(out["action"] == "dispatch" and len(out["runs"]) == 1 and state(t)["runs"][0]["worktree"] is None,
          "[W7] delegate mode sends one run to one executor, in place")


def test_fan_in_waits():
    root = repo()
    t, out = start(root, [item("A", ["mod.py"]), item("B", ["other.py"]),
                          item("C", ["README.md"], depends=["1", "2"])])
    check(out["action"] == "dispatch" and [r["items"] for r in out["runs"]] == [["1"], ["2"]],
          "[W15] an item waiting on two runs waits for the next round")


# ---------------------------------------------------------------- questions, stops, decisions

def test_question_round_and_block():
    root = repo()
    q = {"type": "scope", "text": "Which name?", "default": "foo", "because": "README"}
    t, out = start(root, [item("A", ["mod.py"], needs=["Q1"]), item("B", ["other.py"])],
                   questions=[q, {"type": "scope", "text": "Tabs?", "default": "no"}])
    check(out["action"] == "ask" and out["questions"][0]["default"] == "foo" and out["plan_items"],
          "[W3] start prints the question round with defaults and the plan")
    refused("open_questions", 1, "next", "--task", t)
    run("answer", "--defaults", "--task", t)
    check(state(t)["questions"][0]["answer_source"] == "default_accepted", "[W3] --defaults settles the defaults")
    out, _ = run("next", "--task", t)
    check(out["action"] == "dispatch" and "Q1: Which name? = foo" in open(state(t)["runs"][0]["brief"]).read(),
          "[W4] the brief carries the settled answer")
    check("Q2: Tabs? = no" in open(state(t)["runs"][1]["brief"]).read(),
          "[W4] an answer no item needs goes into every brief")
    run("block", "2", "--approval", "delete other.py", "--task", t)
    append(os.path.join(state(t)["runs"][0]["dir"], "mod.py"), "#\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and out["approvals"] == ["2"] and "never approve" in out["next"],
          "[W5] an approval stops the task once the other work is done")
    refused("task_stopped", 1, "plan", "--task", t)
    run("resume", "--deny", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and "The user refused: delete other.py" in open(out["brief"]).read(),
          "[W5] the refusal reaches the retried item")
    run("block", "2", "--question", "Keep X?", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and out["questions"][0]["text"] == "Keep X?", "[W5] a mid-task question stops")
    out, _ = run("answer", "--id", "Q3", "--source", "user", "--text", "yes", "--task", t)
    check(it(t, "2")["status"] == "pending" and "resume" in out["next"], "[W5] the answer frees the item")
    out, _ = run("answer", "--id", "Q1", "--source", "user", "--text", "bar", "--task", t)
    check(out["answered"][0]["affected"] == ["1"], "[W4] a changed answer names the done items it affects")


def test_plan_edit():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"]), item("B", ["mod.py"], check_cmd=["false"])])
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    plan = json.load(open(os.path.join(t, "plan.json")))
    check([i["id"] for i in plan["items"]] == ["1", "2"], "[W2] the task's plan.json carries ids")
    check(not any("status" in i for i in plan["items"]), "[W2] the task's plan.json carries no item status")
    plan["items"][1]["check_cmd"] = ["true"]
    plan["items"].append({"title": "C", "goal": "g", "covers": ["R1"], "files": ["other.py"], "check_cmd": ["true"]})
    with open(os.path.join(t, "plan.json"), "w") as f:
        json.dump(plan, f)
    out, _ = run("plan", "--task", t)
    check(out["kept"] == ["1", "2"] and out["added"] == ["3"], "[W2] plan keeps started items and adds new ones")
    path = plan_file([{"id": "a", "title": "D", "goal": "g", "covers": ["R1"], "files": ["README.md"],
                       "check_cmd": ["true"]},
                      {"id": "b", "title": "E", "goal": "g", "covers": ["R1"], "files": ["README.md"],
                       "check_cmd": ["true"], "depends": ["a"]}])
    out, _ = run("plan", path, "--task", t)
    check(out["added"] == ["4", "5"] and it(t, "5")["depends"] == ["4"] and it(t, "3")["status"] == "pending",
          "[W2] a partial plan adds items, maps its own ids in depends and keeps the items it leaves out")
    out, _ = run("plan", plan_file([{"id": "3", "status": "dropped"}]), "--task", t)
    check(out["dropped"] == ["3"], "[W2] an item is dropped by status dropped")


def test_plan_leaves_failed_and_blocked_items():
    root = repo()
    t, _ = start(root, [item("Break", ["mod.py"]), item("Park", ["mod.py"], check_cmd=["true"]),
                        item("Ask", ["mod.py"], check_cmd=["true"])])
    path = os.path.join(t, "plan.json")
    append(os.path.join(root, "mod.py"), "def base():\n    return 2\n")
    for code in ("check_failed", "check_failed", "item_failed"):
        refused(code, 1, "done", "1", "--task", t)
    run("block", "2", "--approval", "delete mod.py", "--task", t)
    run("block", "3", "--question", "Which title?", "--task", t)
    plan = json.load(open(path))
    plan["items"].append(item("C", ["README.md"], check_cmd=["true"]))
    with open(path, "w") as f:
        json.dump(plan, f)
    out, _ = run("plan", "--task", t)  # before the next `next`: the task is still running
    check(out["added"] == ["4"] and "1" not in out["edited"] and it(t, "1")["status"] == "failed"
          and it(t, "1")["tries"] == 3,
          "[W2] a plan that only adds an item leaves a failed item failed, with its tries, and does not list it")
    check(it(t, "2")["status"] == "blocked" and it(t, "2")["block"]["text"] == "delete mod.py",
          "[W2] a plan that only adds an item leaves a blocked item blocked, with its block")
    ask = it(t, "3")  # `block --question` adds the need in the state alone: the file `start` wrote has none
    check(out["edited"] == [] and ask["status"] == "blocked" and ask["needs"] == [ask["block"]["question"]],
          "[W2] a plan that only adds an item leaves an item blocked on a question blocked, with its need")
    plan = json.load(open(path))  # that plan rewrote the file from the state, so item 3 now lists the need
    check(plan["items"][2]["needs"] == ask["needs"], "[W2] the rewritten plan.json lists the blocked item's need")
    plan["items"].append(item("D", ["README.md"], check_cmd=["true"]))
    with open(path, "w") as f:
        json.dump(plan, f)
    out, _ = run("plan", "--task", t)
    check(out["edited"] == [] and it(t, "3")["status"] == "blocked",
          "[W2] nor is the item unblocked when the file does list the need its block added")
    plan = json.load(open(path))
    plan["items"][0]["status"] = "pending"
    plan["items"][2]["check_cmd"] = [TEST]  # the check_broken recovery: the coordinator fixes the check
    with open(path, "w") as f:
        json.dump(plan, f)
    out, _ = run("plan", "--task", t)
    check(out["edited"] == ["1", "3"] and out["added"] == [] and it(t, "1")["status"] == "pending"
          and it(t, "1")["tries"] == 0,
          "[W2] status pending in the plan file sets a failed item to pending with no tries used, as edited")
    ask = it(t, "3")
    check(ask["status"] == "pending" and ask["block"] is None and ask["needs"] == [],
          "[W2] an edit to an item blocked on a question withdraws the question, so the item reruns without a stop")


def test_decide_and_status():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    refused("bad_input", 2, "decide", "--question", "Which?", "--chosen", "x", "--reject", "y", "--task", t)
    out, _ = run("decide", "--question", "Which?", "--chosen", "x", "--reject", "y::slower", "--because", "bench",
                 "--task", t)
    run("decide", "--question", "Which?", "--chosen", "z", "--because", "new bench", "--supersedes", out["id"],
        "--task", t)
    st, _ = run("status", "--task", t)
    check(st["decisions"][0]["superseded_by"] == "D2" and "next" in st["next"] and st["active_runs"],
          "[W8] decisions are kept with rejected options; status names the next command")


def test_stop_finish_mark_log():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    refused("not_finished", 1, "finish", "--task", t)
    run("stop", "--condition", "user", "--detail", "pause", "--task", t)
    refused("task_stopped", 1, "finish", "--task", t)
    run("resume", "--task", t)
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    append(os.path.join(root, "other.py"), "#\n")
    err = refused("uncommitted_changes", 1, "next", "--task", t)
    check("other.py" in err, "[W14] finish refuses changes made during the task that are not committed")
    sh(root, "git", "checkout", "other.py")
    run("finish", "--task", t)
    refused("bad_input", 2, "mark", "--mark", "reworked", "--task", t)
    run("mark", "--mark", "accepted", "--task", t)
    check(state(t)["mark"]["mark"] == "accepted", "[W11] the mark is recorded")
    run("log", "wrong_engagement", "--task", t)
    check(state(t)["status"] == "handed_back", "[W1] a wrong engagement hands the task back")


# ---------------------------------------------------------------- faults

def test_faults():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    with open(os.path.join(t, "record.jsonl"), "a") as f:
        f.write('{"torn')
    run("status", "--task", t)
    run("decide", "--question", "q", "--chosen", "c", "--because", "b", "--task", t)
    check(all(isinstance(e, dict) for e in events(t)), "[W12] a torn record line is cut on the next write")
    lock = os.path.join(t, ".lock")
    with open(lock, "w") as f:
        f.write("999999999")
    if os.name == "nt":  # there the script cannot ask whether a process is alive, so it never takes a lock over
        print("NOTE [W12] not checked here: on Windows a dead process's lock is never taken over; "
              "checked instead that the refusal says to delete the file")
        with mock.patch.object(ad.state, "LOCK_WAIT_S", 0.2):
            err = refused("task_locked", 3, "decide", "--question", "q2", "--chosen", "c", "--because", "b",
                          "--task", t)
        check("on Windows a lock is never taken over" in err and "delete that file" in err,
              "[W12] on Windows a lock left by a dead process is refused with what to do")
        os.remove(lock)
    else:
        run("decide", "--question", "q2", "--chosen", "c", "--because", "b", "--task", t)
        check(not os.path.exists(lock), "[W12] a lock left by a dead process is taken over")
    with open(lock, "w") as f:
        f.write(str(os.getpid()))
    with mock.patch.object(ad.state, "LOCK_WAIT_S", 0.2):
        refused("task_locked", 3, "decide", "--question", "q3", "--chosen", "c", "--because", "b", "--task", t)
    os.remove(lock)
    with open(os.path.join(t, "state.json"), "w") as f:
        f.write("{")
    refused("state_unreadable", 3, "status", "--task", t)
    check(open(os.path.join(t, "state.json")).read() == "{", "[W12] unreadable state is never overwritten")


def test_no_git_workspace():
    root = os.path.join(TMP, "plain")
    os.makedirs(root)
    append(os.path.join(root, "a.txt"), "a\n")
    t, out = start(root, [item("A", ["a.txt"], check_cmd=["true"]), item("B", ["b.txt"], check_cmd=["true"])],
                   check_cmd=())
    check(out["action"] == "do_yourself" and out["items"] == ["1"], "[W13] without git the writers take turns")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["items"] == ["2"], "[W13] the next writer goes after")


# ---------------------------------------------------------------- 0.4.0: the audit's fixes

FAIL_CHECK = "test -f no-such-file"


def fail_three(t, i="1"):
    for code in ("check_failed", "check_failed", "item_failed"):
        err = refused(code, 1, "done", i, "--task", t)
    return err


def read(path, mode="r"):
    with open(path, mode) as f:
        return f.read()


def write(path, data):
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)


def test_restore_with_root_below_the_git_top():
    weird = 'we"ird.txt'  # git prints this name in quotes, with the quote escaped, unless asked for -z
    if os.name == "nt":  # `"` cannot be in a file name there; git quotes this name too, and prints it in UTF-8
        weird = "w\u00e9 ird.txt"
    top = repo({"sub/mod.py": "A = 1\n", "sub/other.py": "X = 1\n", f"sub/{weird}": "w\n", "top.txt": "t\n"})
    root = os.path.join(top, "sub")
    t, out = start(root, [item("Break", ["mod.py", weird], check_cmd=[FAIL_CHECK]),
                          item("Half", ["other.py"], check_cmd=["true"])], "--max-parallel", "1", check_cmd=())
    check(out["action"] == "do_yourself" and out["items"] == ["1", "2"], "[H1] both items are one run, in place")
    append(os.path.join(root, "mod.py"), "A = 2\n")
    append(os.path.join(root, weird), "more\n")
    err = fail_three(t)
    check("back as they were" in err and read(os.path.join(root, "mod.py")) == "A = 1\n"
          and read(os.path.join(root, weird)) == "w\n",
          "[H1] with the root below the git top, a failed item's tracked files are restored, not deleted")
    patch = read(os.path.join(t, "patches", "1.patch"))
    check("A = 2" in patch and "more" in patch, "[H1] the failed diff of both files is kept")
    append(os.path.join(root, "other.py"), "# half\n")
    run("block", "2", "--question", "Which?", "--task", t)
    check(read(os.path.join(root, "other.py")) == "X = 1\n" and sh(top, "git", "status", "--porcelain") == "",
          "[H1] block restores the file too, and nothing is deleted or left staged")


def test_plan_refuses_files_with_uncommitted_changes():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    append(os.path.join(root, "other.py"), "# user wip\n")
    append(os.path.join(root, "new.txt"), "user new\n")
    plan = json.loads(read(os.path.join(t, "plan.json")))
    for name, text in (("other.py", "X = 1\n# user wip\n"), ("new.txt", "user new\n")):
        write(os.path.join(t, "plan.json"), json.dumps({**plan, "items": plan["items"] + [
            item("B", [name], check_cmd=["true"])]}))
        err = refused("dirty_files", 1, "plan", "--task", t)
        check(name in err and "resolves: needs_user" in err and len(state(t)["items"]) == 1
              and read(os.path.join(root, name)) == text,
              f"[H2] plan refuses an item over a file with uncommitted changes, and changes nothing: {name}")
    append(os.path.join(root, "mod.py"), "# partial work of item 1\n")
    write(os.path.join(t, "plan.json"), json.dumps({**plan, "items": plan["items"] + [
        item("C", ["README.md"], check_cmd=["true"])]}))
    out, _ = run("plan", "--task", t)
    check(out["added"] == ["2"] and out["kept"] == ["1"],
          "[H2] the half-made work of an item that is still open does not stop a plan")


def test_windows_never_probes_a_pid():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    lock = os.path.join(t, ".lock")
    write(lock, "999999999")
    with mock.patch.object(ad.state.os, "name", "nt"), \
            mock.patch.object(ad.state.os, "kill", side_effect=AssertionError("os.kill ends a process on Windows")):
        check(ad.state._holder_alive(lock) is True, "[H3] on Windows the lock holder is taken as alive, unprobed")
        with mock.patch.object(ad.state, "LOCK_WAIT_S", 0.2):
            err = refused("task_locked", 3, "decide", "--question", "q", "--chosen", "c", "--because", "b",
                          "--task", t)
    check("delete that file" in err and os.path.exists(lock), "[H3] the error says how to clear a dead lock there")
    os.remove(lock)


def test_saved_patch_keeps_bytes():
    root = repo()
    crlf, latin = os.path.join(root, "crlf.txt"), os.path.join(root, "latin.txt")
    write(crlf, b"a\r\nb\r\n")
    write(latin, b"caf\xe9\n")
    sh(root, "git", "add", ".")
    sh(root, "git", "commit", "-qm", "bytes")
    t, _ = start(root, [item("A", ["crlf.txt", "latin.txt"], check_cmd=[FAIL_CHECK])], check_cmd=())
    write(crlf, b"a\r\nB\r\nc\r\n")
    write(latin, b"caf\xe9 au lait\n")
    fail_three(t)
    check(read(crlf, "rb") == b"a\r\nb\r\n" and read(latin, "rb") == b"caf\xe9\n",
          "[M1] a failed item's CRLF and non-UTF-8 files are restored")
    sh(root, "git", "apply", os.path.join(t, "patches", "1.patch"))
    check(read(crlf, "rb") == b"a\r\nB\r\nc\r\n" and read(latin, "rb") == b"caf\xe9 au lait\n",
          "[M1] the saved patch applies and gives the attempt back byte for byte")


def test_repo_without_a_commit():
    root = os.path.join(TMP, "unborn")
    os.makedirs(root)
    sh(root, "git", "init", "-q")
    append(os.path.join(root, "a.txt"), "a\n")
    err = refused("no_commit", 1, "start", "--root", root, "--statement", "s", "--plan",
                  plan_file([item("A", ["a.txt"])]))
    check("resolves: needs_user" in err and not os.path.exists(os.path.join(root, C.TASK_DIR)),
          "[M2] start refuses a repository with no commit, before it creates anything")


def test_plan_ids_that_look_generated():
    t, _ = start(repo(), [dict(item("A", ["mod.py"]), id="0"), dict(item("B", ["other.py"]), id="1", depends=["0"]),
                          dict(item("C", ["README.md"]), id="2", depends=["1"])])
    got = {x["title"]: (x["id"], x["depends"]) for x in state(t)["items"]}
    check(got == {"A": ("1", []), "B": ("2", ["1"]), "C": ("3", ["2"])},
          f"[M3] plan ids 0, 1, 2 give three items with their own depends: {got}")


def test_start_says_where_the_commits_go():
    root = repo()
    _, out = start(root, [item("A", ["mod.py"])])
    branch = sh(root, "git", "symbolic-ref", "--short", "HEAD").strip()
    check(f"branch {branch}" in out["commits"] and out["next"].startswith("before anything else, write the user one line that names the branch: ")
          and out["commits"] in out["next"],
          "[M4] start names the branch the items are committed on, and says to tell the user")
    sh(root, "git", "checkout", "-q", "--detach")
    _, out = start(root, [item("B", ["other.py"])])
    check("detached HEAD" in out["commits"], "[M4] start says so when HEAD is detached")
    _, out = start(root, [item("C", ["README.md"])], questions=[{"type": "scope", "text": "T?", "default": "no"}])
    check(out["action"] == "ask" and "commits" in out and out["plan_items"][0]["title"] == "C"
          and out["plan"].endswith("plan.json"),
          "[M4][L1] the question round carries it too; the item list no longer hides the plan path")


def test_no_git_failure_wording():
    root = os.path.join(TMP, "plain-fail")
    os.makedirs(root)
    append(os.path.join(root, "a.txt"), "a\n")
    t, out = start(root, [item("A", ["a.txt"], check_cmd=[FAIL_CHECK])], check_cmd=())
    check("commits" not in out, "[M4] without git, start promises no commits")
    append(os.path.join(root, "a.txt"), "change\n")
    err = fail_three(t)
    check("left as they are" in err and "back as they were" not in err
          and read(os.path.join(root, "a.txt")) == "a\nchange\n",
          "[M6] without git a failed item's files are not restored, and the error says so")


def test_missing_review_shows_in_the_summary():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])], "--mode", "delegate")
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    for _ in (1, 2):  # the review executor is asked twice and writes no review.md either time
        out, _ = run("next", "--task", t)
        check(out["action"] == "review", "[M7] a review that wrote nothing is asked for once more")
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["review"] is None and out["review_state"] == "missing",
          "[M7] the summary says the review is missing")
    check(os.path.isfile(re.search(r"read (\S+report\.md)", out["next"]).group(1)) and "mark --mark" in out["next"],
          "[L1] the summary's next names the report instructions, a file that exists, and the mark command")
    st, _ = run("status", "--task", t)
    check(" finish " in st["next"], "[L1] status on a complete task names finish")
    out, _ = run("finish", "--task", t)
    check(out["action"] == "report" and out["review_state"] == "missing", "[L1] finish again prints the summary")


def test_error_text_is_bounded():
    root = repo()
    noisy = f"{PY} -c \"print('x' * 300000); raise SystemExit(1)\""
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=[noisy])], check_cmd=())
    append(os.path.join(root, "mod.py"), "#\n")
    err = refused("check_failed", 1, "done", "1", "--task", t)
    check(len(err) < C.TAIL_CHARS + 2000 and "cut to the last" in err and os.path.join(t, "logs") in err,
          f"[M8] a check that prints one very long line gives a short error that names the log ({len(err)} chars)")
    many = [f"f{n}.txt" for n in range(C.NAMES_SHOWN + 5)]
    check(C.names(many).endswith("f19.txt and 5 more") and C.names(many[:2]) == "f0.txt, f1.txt",
          "[M8] a long list of file names is cut, with a count of the rest")


def test_outside_changes_are_never_blindly_reverted():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    append(os.path.join(root, "mod.py"), "#\n")
    os.remove(os.path.join(root, "other.py"))  # someone else's doing
    err = refused("outside_files", 1, "done", "1", "--task", t)
    check("never revert a change you did not make" in err and "block 1 --approval" in err,
          "[M9] outside_files tells the executor to undo only its own changes")


def test_next_steps_and_input_checks():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"]),
                        {"title": "Read", "goal": "g", "covers": ["R1"], "check": ["c"]}])
    out, _ = run("decide", "--question", "q", "--chosen", "c", "--because", "b", "--task", t)
    check(out["next"], "[L1] decide prints a next")
    err = refused("bad_input", 2, "log", "tokens", "--data", "[1]", "--task", t)
    check("JSON object" in err, "[L3] log --data must be an object")
    err = refused("bad_input", 2, "done", "--task", t)
    check(f"next: python3 {shlex.quote(C.SCRIPT)} done --help" in err, "[L1] a usage error's next is a command that runs")
    r1 = state(t)["runs"][0]
    append(os.path.join(r1["dir"], "mod.py"), "#\n")
    run("done", "1", "--task", t)
    append(os.path.join(t, "results", "2.md"), "r\n")
    run("done", "2", "--task", t)
    check(it(t, "2")["result"] == os.path.join(t, "results", "2.md"),
          "[L1] a read-only item's result is recorded when --result is left out")
    plan = json.loads(read(os.path.join(t, "plan.json")))
    for i in ("1", "9"):
        write(os.path.join(t, "plan.json"), json.dumps({**plan, "items": [{"id": i, "status": "dropped"}]}))
        err = refused("plan_invalid", 2, "plan", "--task", t)
        check("cannot be dropped" in err, f"[L3] dropping a done or unknown item is refused, not ignored: {i}")
    t2, _ = start(repo(), [item("A", ["mod.py"]), item("B", ["other.py"])],
                  questions=[{"type": "scope", "text": "T?", "default": "no"}])  # a question round: nothing runs yet
    plan2 = json.loads(read(os.path.join(t2, "plan.json")))
    for _ in (1, 2):
        write(os.path.join(t2, "plan.json"), json.dumps({**plan2, "items": [{"id": "2", "status": "dropped"}]}))
        run("plan", "--task", t2)
    check(it(t2, "2")["status"] == "dropped", "[L3] the same drop applied twice is accepted")
    for bad in (-5, "10", 1.5, True):
        path = plan_file([item("B", ["mod.py"])])
        write(path, json.dumps({**json.loads(read(path)), "check_timeout_s": bad}))
        err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", path)
        check("check_timeout_s" in err, f"[L3] check_timeout_s must be a whole number of seconds: {bad!r}")
    run("log", "wrong_engagement", "--task", t)
    for cmd in (["plan"], ["finish"], ["done", "1"], ["annotate", "--item", "1", "--list"]):
        refused("handed_back", 1, *cmd, "--task", t)
    out, _ = run("status", "--task", t)
    check(out["status"] == "handed_back", "[L3] a handed-back task refuses work and still answers status")


def test_worktree_changes_outside_every_item_are_saved():
    root = repo()
    t, _ = start(root, [item("Mod", ["mod.py"]), item("Other", ["other.py"])])
    r1, r2 = state(t)["runs"]
    append(os.path.join(r1["dir"], "mod.py"), "# change\n")
    run("done", "1", "--task", t)
    append(os.path.join(r2["dir"], "README.md"), "outside every item\n")  # and its executor never calls done
    out, _ = run("next", "--task", t)
    patch = os.path.join(t, "patches", f"{r2['id']}-outside.patch")
    check(out["outside_changes"]["patches"] == [patch] and "outside every item" in read(patch)
          and read(os.path.join(root, "README.md")) == "# r\n",
          "[L4] a worktree's tracked change that no item owns is saved as a patch and reported, not lost")


def test_lock_takeover_is_one_at_a_time():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    lock = os.path.join(t, ".lock")
    decide = ("decide", "--question", "q", "--chosen", "c", "--because", "b", "--task", t)
    write(lock, "999999999")       # its process is gone
    write(lock + ".takeover", "")  # another command is taking the lock over right now
    with mock.patch.object(ad.state, "LOCK_WAIT_S", 0.3):
        refused("task_locked", 3, *decide)
    check(read(lock) == "999999999", "[L5] while one command takes a dead lock over, no other removes the lock")
    os.utime(lock + ".takeover", (0, 0))  # that command died long ago
    if os.name == "nt":
        print("NOTE [L5] not checked here: on Windows a dead process's lock is never taken over, with or without "
              "a takeover marker; checked instead that the lock is left alone")
        with mock.patch.object(ad.state, "LOCK_WAIT_S", 0.3):
            refused("task_locked", 3, *decide)
        check(read(lock) == "999999999", "[L5] on Windows a dead lock is left where it is")
        return
    run(*decide)
    check(not os.path.exists(lock) and not os.path.exists(lock + ".takeover"),
          "[L5] a takeover marker left by a dead command is cleared, and the lock is taken over")


def test_clash_branch_is_reported():
    root = repo()
    t, _ = start(root, [item("Mod", ["mod.py"]), item("Other", ["other.py"])])
    runs = state(t)["runs"]
    for r, (i, name) in zip(runs, (("1", "mod.py"), ("2", "other.py"))):
        append(os.path.join(r["dir"], name), "# change\n")
        run("done", i, "--task", t)
    append(os.path.join(root, "mod.py"), "# user edit\n")
    sh(root, "git", "commit", "-qam", "user")
    run("next", "--task", t)
    append(os.path.join(root, "mod.py"), "# redone\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    while out["action"] == "review":
        out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["branches_left"] == [runs[0]["branch"]]
          and runs[0]["branch"] in sh(root, "git", "branch"),
          "[L7] the summary names the branch a clashing attempt was left on")


def test_file_names_are_not_patterns():
    if os.name == "nt":  # `*` cannot be in a file name there
        print("NOTE not checked here: Windows cannot hold a file named `a*.txt`, which this test is about")
        return
    root = repo({"a*.txt": "star\n", "ab.txt": "plain\n", "ac.txt": "c\n"})
    append(os.path.join(root, "ab.txt"), "user wip\n")  # dirty before the task, and not a planned file
    t, _ = start(root, [item("A", ["a*.txt"], check_cmd=[FAIL_CHECK])], check_cmd=())
    append(os.path.join(root, "a*.txt"), "attempt\n")
    fail_three(t)
    check(read(os.path.join(root, "a*.txt")) == "star\n" and read(os.path.join(root, "ab.txt")) == "plain\nuser wip\n",
          "[L9] restoring a file named a*.txt does not revert the user's ab.txt")
    patch = read(os.path.join(t, "patches", "1.patch"))
    check("attempt" in patch and "user wip" not in patch, "[L9] and the saved patch holds only that file")


def test_cli_runs_from_another_folder():
    scripts = os.path.dirname(C.SCRIPT)

    def listing():
        return sorted(os.path.join(d, f) for d, _, fs in os.walk(scripts) for f in fs)
    before = listing()
    root = repo()
    elsewhere = os.path.join(TMP, "elsewhere")
    os.makedirs(elsewhere)
    env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}

    def cli(flags, *args, code=0):
        p = subprocess.run([sys.executable, *flags, C.SCRIPT, *args], cwd=elsewhere, env=env,
                           capture_output=True, text=True)
        check(p.returncode == code, f"[L2] python3 {' '.join(flags)} decompose.py {args[0]} exited "
                                    f"{p.returncode}, expected {code}\n{p.stderr}")
        return (json.loads(p.stdout) if p.stdout.strip() else None), p.stderr
    safe = ["-P"] if sys.version_info >= (3, 11) else []  # -P is new in Python 3.11
    out, _ = cli(["-I"], "doctor", "--root", root)
    check(out["git"]["top"] == real(root), "[L2] the script finds its ad/ package under python3 -I")
    out, _ = cli(safe, "start", "--root", root, "--statement", "do it", "--plan", plan_file([item("A", ["mod.py"])]))
    t = out["task_dir"]
    check(out["action"] == "do_yourself" and t.startswith(real(root)), "[L8] the real CLI starts a task from another folder")
    _, err = cli(safe, "done", "1", "--task", t, code=1)
    check(err.startswith("ERROR [no_changes] ") and "\nresolves: needs_fix\nnext: " in err,
          "[L8] an error goes to stderr in the documented three lines, with exit code 1")
    append(os.path.join(root, "mod.py"), "#\n")
    out, _ = cli(safe, "done", "1", "--task", t)
    check(out["status"] == "done" and log_subjects(root)[0] == "A", "[L8] the real CLI commits the item")
    out, _ = cli(safe, "next", "--task", t)
    check(out["action"] == "report" and out["status"] == "complete", "[L8] and finishes the task")
    _, err = cli(safe, "frobnicate", code=2)
    check(err.startswith("ERROR [bad_input] "), "[L8] a usage error has the same form, with exit code 2")
    check(listing() == before, "[L2] running the script writes nothing, such as __pycache__, into the skill folder")


def test_every_flag_has_help():
    sub = next(a for a in dc.build_parser()._actions if isinstance(a, dc.argparse._SubParsersAction))
    bare = [f"{name} {a.dest}" for name, p in sub.choices.items() for a in p._actions if not a.help]
    check(not bare, f"[L6] every flag and argument has help text: {bare}")


# ---------------------------------------------------------------- 0.4.0: the second review's fixes

def edit_plan(t, change):
    """Load the task's plan.json, let `change` alter it, and write it back."""
    plan = json.loads(read(os.path.join(t, "plan.json")))
    change(plan)
    write(os.path.join(t, "plan.json"), json.dumps(plan))


def test_hooks_never_see_literal_pathspecs():
    if os.name == "nt":  # `*` cannot be in a file name there
        print("NOTE not checked here: Windows cannot hold a file named `a*.txt`, which this test is about")
        return
    hook = ('#!/bin/sh\n[ -z "$GIT_LITERAL_PATHSPECS" ] || { echo "the hook sees GIT_LITERAL_PATHSPECS" >&2; exit 1; }\n'
            'files=$(git diff --cached --name-only -- "*.py")\n'
            '[ -n "$files" ] || { echo "the hook\'s glob found no staged file" >&2; exit 1; }\n')
    for sub in ("", "sub/"):  # the root is the top of the repository, then a folder below it
        top = repo({f"{sub}a*.py": "star\n", f"{sub}ab.py": "plain\n", f"{sub}:odd.py": "odd\n",
                    f"{sub}:del.py": "del\n", "top.txt": "t\n"})
        root = os.path.join(top, sub).rstrip("/")
        write(os.path.join(top, ".git", "hooks", "pre-commit"), hook)
        os.chmod(os.path.join(top, ".git", "hooks", "pre-commit"), 0o755)
        append(os.path.join(root, "ab.py"), "user wip\n")  # dirty before the task, and not a planned file
        sh(root, "git", "add", "ab.py")                     # and staged, which a pattern in a git call would undo
        t, _ = start(root, [item("Pass", ["a*.py", ":odd.py"], check_cmd=["true"]),
                            item("Break", ["a*.py", ":odd.py", ":del.py", "a?.py"], check_cmd=[FAIL_CHECK])],
                     "--new-files",
                     check_cmd=())
        append(os.path.join(root, "a*.py"), "work\n")
        append(os.path.join(root, ":odd.py"), "work\n")
        out, _ = run("done", "1", "--task", t)
        shown = sh(top, "git", "show", "--format=%s", "--name-only", "-z", "HEAD")
        check(out["commit"] and shown.replace("\n", "").rstrip("\0").split("\0")[1:] == [f"{sub}:odd.py",
                                                                                        f"{sub}a*.py"],
              f"[R1] a hook that lists *.py sees the staged files; the commit holds a*.py and :odd.py only "
              f"(root {sub or '.'})")
        for name in ("a*.py", ":odd.py", "a?.py"):  # a?.py is new, and as a pattern it would match ab.py
            append(os.path.join(root, name), "attempt\n")
        os.remove(os.path.join(root, ":del.py"))
        fail_three(t, "2")
        check(read(os.path.join(root, "a*.py")) == "star\nwork\n" and read(os.path.join(root, ":odd.py")) == "odd\nwork\n"
              and not os.path.exists(os.path.join(root, "a?.py")) and read(os.path.join(root, ":del.py")) == "del\n"
              and read(os.path.join(root, "ab.py")) == "plain\nuser wip\n"
              and sh(top, "git", "status", "--porcelain") == f"M  {sub}ab.py\n",
              f"[R1] files named a*.py, :odd.py and a?.py are restored alone; the user's ab.py stays as it was, staged "
              f"(root {sub or '.'})")
        patch = read(os.path.join(t, "patches", "2.patch"))
        check("attempt" in patch and "user wip" not in patch and "deleted file" in patch,
              "[R1] and the saved patch holds those files only, the deleted :del.py among them")


def below_top():
    top = repo({"pkg/mod.py": "A = 1\n", "pkg/other.py": "X = 1\n", "pkg/third.py": "T = 1\n", "top.txt": "top\n",
                "user.txt": "u\n"})
    return top, os.path.join(top, "pkg")


def test_worktree_runs_with_the_root_below_the_top():
    top, root = below_top()
    t, _ = start(root, [item("Mod", ["mod.py"], check_cmd=["true"]), item("Other", ["other.py"], check_cmd=["true"]),
                        item("Third", ["third.py"], check_cmd=[FAIL_CHECK])], check_cmd=())
    r1, r2, r3 = state(t)["runs"]
    check(all(r["worktree"] and r["dir"] == os.path.join(r["worktree"], "pkg") for r in (r1, r2, r3)),
          "[R2] each run works in the root's folder inside its own worktree")
    append(os.path.join(r1["dir"], "mod.py"), "A = 2\n")
    append(os.path.join(r1["worktree"], "top.txt"), "an edit outside the root\n")
    err = refused("outside_files", 1, "done", "1", "--task", t)
    check("../top.txt" in err, "[R2] done refuses a tracked change outside the root, in a worktree")
    write(os.path.join(r1["worktree"], "top.txt"), "top\n")
    write(os.path.join(r1["worktree"], "new-outside.txt"), "new\n")
    out, _ = run("done", "1", "--task", t)
    check(out["not_committed"] == ["../new-outside.txt"], "[R2] a new file outside the root is named, not committed")
    append(os.path.join(r2["dir"], "other.py"), "X = 2\n")
    run("done", "2", "--task", t)
    append(os.path.join(r2["worktree"], "top.txt"), "a late edit outside the root\n")  # after its last done
    append(os.path.join(r3["dir"], "third.py"), "T = 2\n")
    err = fail_three(t, "3")
    check("back as they were" in err and read(os.path.join(r3["dir"], "third.py")) == "T = 1\n"
          and "T = 2" in read(os.path.join(t, "patches", "3.patch")),
          "[R2] a failed item in a worktree below the top is restored, and its diff kept")
    out, _ = run("next", "--task", t)
    patch = os.path.join(t, "patches", f"{r2['id']}-outside.patch")
    check(out["outside_changes"]["patches"] == [patch] and "a late edit outside the root" in read(patch),
          "[R2] a worktree's tracked change outside the root is saved as a patch when the run lands")
    check(read(os.path.join(top, "new-outside.txt")) == "new\n" and read(os.path.join(top, "top.txt")) == "top\n"
          and sh(top, "git", "status", "--porcelain") == "?? new-outside.txt\n",
          "[R2] and its new file there is copied to the main folder; nothing else is left changed")
    check(log_subjects(top)[:2] == ["Other", "Mod"], "[R2] both items landed")


def test_in_place_run_with_the_root_below_the_top():
    top, root = below_top()
    append(os.path.join(top, "user.txt"), "the user's own work, from before the task\n")
    t, out = start(root, [item("Mod", ["mod.py"], check_cmd=["true"])], check_cmd=())
    check(out["action"] == "do_yourself", "[R2] one run works in place")
    append(os.path.join(root, "mod.py"), "A = 2\n")
    append(os.path.join(top, "top.txt"), "an edit outside the root\n")
    err = refused("outside_files", 1, "done", "1", "--task", t)
    check("../top.txt" in err and "user.txt" not in err,
          "[R2] done refuses a tracked change outside the root, and not what was changed before the run")
    write(os.path.join(top, "top.txt"), "top\n")
    out, _ = run("done", "1", "--task", t)
    check(out["status"] == "done" and sh(top, "git", "status", "--porcelain") == " M user.txt\n",
          "[R2] with the change undone the item commits, and the user's file is as it was")


def test_handing_back_names_what_is_left():
    root = repo()
    t, _ = start(root, [item("Mod", ["mod.py"]), item("Other", ["other.py"])])
    runs = state(t)["runs"]
    append(os.path.join(runs[0]["dir"], "mod.py"), "# unfinished\n")
    out, _ = run("log", "wrong_engagement", "--task", t)
    left = out["worktrees_left"]
    check([(x["worktree"], x["branch"]) for x in left] == [(r["worktree"], r["branch"]) for r in runs]
          and all(os.path.isdir(x["worktree"]) for x in left) and left[0]["items"] == ["1"],
          "[R3] handing a task back lists each worktree and branch it leaves")
    check("tell the user" in out["next"] and "git worktree remove" in out["next"] and "git branch -D" in out["next"]
          and "do not remove them yourself" in out["next"] and out["next"].endswith("without this method"),
          "[R3] and says how the user removes them")
    out, _ = run("next", "--task", t)
    check(out["action"] == "none" and out["worktrees_left"] == left and "# unfinished" in read(
        os.path.join(runs[0]["dir"], "mod.py")), "[R3] next lists them again, and the unfinished work is still there")
    refused("handed_back", 1, "done", "1", "--task", t)
    t, _ = start(root, [item("Solo", ["README.md"])])
    out, _ = run("log", "wrong_engagement", "--task", t)
    check("worktrees_left" not in out and out["next"] == "carry on as normal work, without this method",
          "[R3] a task with no worktree hands back as before")


def test_a_wrong_check_goes_through_the_user():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["no-such-command-xyz"])], check_cmd=())
    append(os.path.join(root, "mod.py"), "#\n")
    refused("check_broken", 1, "done", "1", "--task", t)
    run("block", "1", "--question", "the check is wrong", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and out["condition"] == "needs_user", "[R4] a wrong check stops the task")
    refused("task_stopped", 1, "plan", "--task", t)
    run("answer", "--id", "Q1", "--source", "user", "--text", "use true", "--task", t)
    run("resume", "--task", t)
    edit_plan(t, lambda p: p["items"][0].update(check_cmd=["true"]))
    out, _ = run("plan", "--task", t)
    check(out["edited"] == ["1"], "[R4] after the user's reply and resume, plan takes the new check")
    run("next", "--task", t)
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    check(it(t, "1")["status"] == "done", "[R4] and the item reruns with it")
    section = read(os.path.join(os.path.dirname(C.REPORT_DOC), "recovery.md")).split("## check_broken")[1].split("##")[0]
    check(0 < section.find("`answer`") < section.find("`resume`") < section.find("run `plan`"),
          "[R4] recovery.md gives that order: answer, resume, then plan")


def test_a_complete_task_stays_complete():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["status"] == "complete", "[R5] the task is complete")
    err = refused("task_complete", 1, "resume", "--task", t)
    check(" finish " in err, "[R5] resume on a complete task is refused, and names finish")
    refused("task_complete", 1, "stop", "--condition", "user", "--detail", "d", "--task", t)
    check(state(t)["status"] == "complete" and state(t)["stop"] is None, "[R5] neither reopens it")
    run("mark", "--mark", "reworked", "--reason", "more", "--task", t)
    check(state(t)["status"] == "active", "[R5] the user's rework still does")


def test_an_answered_block_is_no_edit():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=[FAIL_CHECK])], check_cmd=())
    append(os.path.join(root, "mod.py"), "#\n")
    refused("check_failed", 1, "done", "1", "--task", t)
    run("block", "1", "--question", "Which?", "--task", t)
    plan = json.loads(read(os.path.join(t, "plan.json")))
    check(plan["items"][0]["needs"] == ["Q1"] and plan["questions"][0]["text"] == "Which?",
          "[R6] block writes the question and the item's need of it into plan.json")
    run("next", "--task", t)
    run("answer", "--id", "Q1", "--source", "user", "--text", "this", "--task", t)
    run("resume", "--task", t)
    out, _ = run("plan", "--task", t)
    check(out["edited"] == [] and it(t, "1")["tries"] == 1 and it(t, "1")["needs"] == ["Q1"],
          "[R6] a plan after the answer does not count the item as edited: its tries and its need stay")


def test_a_rework_gets_a_fresh_review():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])], "--mode", "delegate")
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    run("next", "--task", t)
    write(os.path.join(t, "review.md"), "the first review\n")
    run("next", "--task", t)
    run("finish", "--task", t)
    run("mark", "--mark", "reworked", "--reason", "more", "--task", t)
    edit_plan(t, lambda p: p["items"].append(item("B", ["other.py"])))
    run("plan", "--task", t)
    run("next", "--task", t)
    append(os.path.join(root, "other.py"), "#\n")
    run("done", "2", "--task", t)
    for _ in (1, 2):  # the second review's executor writes nothing, twice
        out, _ = run("next", "--task", t)
        check(out["action"] == "review" and not os.path.exists(os.path.join(t, "review.md")),
              "[R7] the review from before the rework is moved out of the way")
    out, _ = run("next", "--task", t)
    kept = [f for f in os.listdir(t) if f.startswith("review-before-")]
    check(out["action"] == "report" and out["review"] is None and out["review_state"] == "missing"
          and len(kept) == 1 and read(os.path.join(t, kept[0])) == "the first review\n",
          "[R7] so it does not pass for the new review, and it is kept under another name")


def test_a_file_name_that_is_not_utf8():
    root = repo()
    try:
        for name in (b"caf\xe9.txt", b"caf\xe9-tracked.txt"):
            with open(os.path.join(os.fsencode(root), name), "wb") as f:
                f.write(b"x\n")
    except (OSError, UnicodeDecodeError):  # this file system takes only UTF-8 names; on Windows every name is Unicode
        print("NOTE [R8] not checked here: this file system cannot hold a file name that is not UTF-8")
        return
    sh(root, "git", "add", "caf\udce9-tracked.txt")
    sh(root, "git", "commit", "-qm", "odd name")
    t, _ = start(root, [item("A", ["mod.py"]), item("Odd", ["caf\udce9-tracked.txt"], check_cmd=["true"])],
                 "--max-parallel", "1")
    check("caf\udce9.txt" in state(t)["start_dirty"], "[R8] start reads a file name that is not UTF-8, and keeps it")
    append(os.path.join(root, "mod.py"), "#\n")
    with open(os.path.join(os.fsencode(root), b"new-\xe9.txt"), "wb") as f:
        f.write(b"n\n")
    out, _ = run("done", "1", "--task", t)
    check(out["not_committed"] == ["new-\udce9.txt"], "[R8] done names a new file whose name is not UTF-8")
    with open(os.path.join(os.fsencode(root), b"caf\xe9-tracked.txt"), "ab") as f:
        f.write(b"y\n")
    out, _ = run("done", "2", "--task", t)
    left = subprocess.run(["git", "status", "--porcelain", "-z"], cwd=root, capture_output=True).stdout
    check(out["commit"] and b"tracked" not in left,
          "[R8] an item commits a file whose name is not UTF-8")
    strict = {**os.environ, "PYTHONIOENCODING": "utf-8:strict"}  # as in a UTF-8 locale; the C locale escapes anyway
    p = subprocess.run([sys.executable, C.SCRIPT, "next", "--task", t], capture_output=True, env=strict)
    check(p.returncode == 0 and b"new-\xe9.txt" in p.stdout and b'"status": "complete"' in p.stdout,
          f"[R8] the real command line prints such a name as its bytes, and finishes the task\n{p.stderr!r}")


def test_plan_values_of_the_wrong_shape():
    root = repo()
    good = item("A", ["mod.py"])

    def plan_with(**over):
        path = plan_file([good])
        write(path, json.dumps({**json.loads(read(path)), **over}))
        return path
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", plan_with(items=5))
    check("`items` must be a list" in err, "[R9] `items` that is not a list is a plan problem, not a traceback")
    refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", plan_with(items="abc"))
    refused("files_not_found", 1, "start", "--separate", "--root", root, "--statement", "s", "--plan",
            plan_with(items=[dict(good, files=5)]))
    refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan",
            plan_with(items=[dict(good, covers=7)]))
    out, _ = run("start", "--separate", "--root", root, "--statement", "s", "--plan", plan_with(requirements=5))
    check(state(out["task_dir"])["requirements"] == ["5"], "[R9] one value where a list is wanted is a list of one")
    for whole in (".", "./.", "./"):
        err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan",
                      plan_with(items=[dict(good, files=[whole])]))
        check("whole root" in err or "must be a path inside the root" in err,
              f"[R10] an item over the whole root is refused: {whole!r}")
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan",
                  plan_with(items=[dict(good, files=["."])]))
    check("whole root" in err, "[R10] `.` is named as the whole root")
    bare = os.path.join(TMP, "bare-folder")
    os.makedirs(bare)
    write(os.path.join(bare, "mod.py"), "A = 1\n")
    with mock.patch.object(ad.commands, "apply_plan", side_effect=RuntimeError("a fault while reading the plan")):
        try:
            run("start", "--root", bare, "--statement", "s", "--plan", plan_with(check_cmd=["true"]))
            check(False, "[R9] the fault is raised")
        except RuntimeError:
            pass
    check(not os.path.exists(os.path.join(bare, C.TASK_DIR)), "[R9] a start that crashes leaves no empty task folder")


def test_answer_names_the_approvals_still_waiting():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"]), item("B", ["mod.py"])])
    run("block", "1", "--question", "Which?", "--task", t)
    run("block", "2", "--approval", "delete a file", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and out["approvals"] == ["2"], "[R11] a question and an approval stop the task")
    out, _ = run("answer", "--id", "Q1", "--source", "user", "--text", "this", "--task", t)
    check("resume --approve <ids> --deny <ids>" in out["next"] and "as the user said" in out["next"],
          "[R11] with an approval still waiting, answer's next is the resume that settles it")
    t, _ = start(root, [item("C", ["other.py"])])
    run("block", "1", "--question", "And?", "--task", t)
    run("next", "--task", t)
    out, _ = run("answer", "--id", "Q1", "--source", "user", "--text", "that", "--task", t)
    check(out["next"] == C.cmd_line(ad.state.Task(t), "resume"), "[R11] with none waiting it is the plain resume")


def test_plan_says_which_edits_it_did_not_apply():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"]), item("B", ["mod.py"])])
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)  # item 1 is done, item 2 is running
    out, _ = run("plan", "--task", t)
    check("ignored_edits" not in out and out["next"] == C.cmd_line(ad.state.Task(t), "next"),
          "[R12] a plan that edits nothing says nothing about edits")

    def both(p):
        p["items"][0]["goal"] = "a new goal for the done item"
        p["items"][1]["goal"] = "a new goal for the running item"
    edit_plan(t, both)
    out, _ = run("plan", "--task", t)
    check(out["ignored_edits"] == ["1", "2"] and out["kept"] == ["1", "2"] and out["edited"] == []
          and "annotate" in out["next"] and "new item" in out["next"] and "a new goal" not in read(
              os.path.join(t, "plan.json")),
          "[R12] an edit to a done or running item is named as not applied, with what to do instead")


def test_a_lock_that_only_looks_alive():
    if os.name == "nt":
        print("NOTE not checked here: on Windows the script never asks whether a lock's process is alive")
        return
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    lock = os.path.join(t, ".lock")
    write(lock, "not a process id")
    with mock.patch.object(ad.state, "LOCK_WAIT_S", 0.2):
        err = refused("task_locked", 3, "decide", "--question", "q", "--chosen", "c", "--because", "b", "--task", t)
    check("ask the user, then delete that file" in err and os.path.exists(lock),
          "[R13] a lock that cannot be told dead says how to clear it, on every system")
    write(lock, str(os.getpid()))  # a live command took the lock between the look and the takeover
    check(ad.state.Task(t)._remove_dead_lock() is True and read(lock) == str(os.getpid())
          and not os.path.exists(lock + ".takeover"),
          "[L5] the takeover looks at the lock again, and leaves one that a live command now holds")
    os.remove(lock)


def test_ignored_planned_files_are_refused():
    root = repo({"mod.py": "A = 1\n", ".gitignore": "build/\n*.log\n", "kept.log": "k\n"})
    sh(root, "git", "add", "-f", "kept.log")
    sh(root, "git", "commit", "-qm", "a tracked file that an ignore pattern matches")
    os.makedirs(os.path.join(root, "build"))
    write(os.path.join(root, "build", "out.txt"), "o\n")
    for files in (["build/out.txt"], ["build/"], ["new.log"]):
        err = refused("ignored_files", 1, "start", "--root", root, "--statement", "s", "--plan",
                      plan_file([item("A", files, check_cmd=["true"])], check_cmd=()), "--new-files")
        check(files[0] in err and "rerun start" in err and not os.path.exists(os.path.join(root, C.TASK_DIR)),
              f"[R14] start refuses a planned file that git ignores, before it creates anything: {files[0]}")
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"]), item("K", ["kept.log"], check_cmd=["true"])],
                 check_cmd=())
    check(len(state(t)["items"]) == 2, "[R14] a tracked file is never ignored, whatever .gitignore says")
    edit_plan(t, lambda p: p["items"].append(item("B", ["build/out.txt"], check_cmd=["true"])))
    err = refused("ignored_files", 1, "plan", "--task", t)
    check("build/out.txt" in err and "rerun plan" in err and len(state(t)["items"]) == 2,
          "[R14] plan refuses it too, and changes nothing")


def test_plan_ignores_a_done_items_dirty_file():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    append(os.path.join(root, "mod.py"), "# the user's edit, after the item was committed\n")
    edit_plan(t, lambda p: p["items"].append(item("C", ["README.md"], check_cmd=["true"])))
    out, _ = run("plan", "--task", t)
    check(out["added"] == ["2"] and out["kept"] == ["1"],
          "[H2] a done item in the plan file does not make its file count as given to an item again")
    edit_plan(t, lambda p: p["items"].append(item("D", ["mod.py"], check_cmd=["true"])))
    refused("dirty_files", 1, "plan", "--task", t)


def test_a_long_list_of_names_is_cut_in_the_error():
    files = {f"f{n:02}.txt": "x\n" for n in range(C.NAMES_SHOWN + 5)}
    root = repo(files)
    for name in files:
        append(os.path.join(root, name), "user wip\n")
    _, out = start(root, [item("A", sorted(files), check_cmd=["true"])], check_cmd=())
    check("f19.txt and 5 more" in out["detail"] and "f20.txt" not in out["detail"],
          "[M8] the stop for files with uncommitted changes cuts a long list")


# ---------------------------------------------------------------- 0.4.0: the third review's fixes

def two_runs_below_top():
    """Two worktree runs with the root below the top; both items are done. Returns (top, root, task, r1, r2)."""
    top, root = below_top()
    t, _ = start(root, [item("Mod", ["mod.py"], check_cmd=["true"]), item("Other", ["other.py"], check_cmd=["true"])],
                 check_cmd=())
    r1, r2 = state(t)["runs"]
    append(os.path.join(r1["dir"], "mod.py"), "A = 2\n")
    run("done", "1", "--task", t)
    append(os.path.join(r2["dir"], "other.py"), "X = 2\n")
    run("done", "2", "--task", t)
    return top, root, t, r1, r2


def test_a_git_repository_made_in_a_worktree_lands():
    top, root, t, r1, _ = two_runs_below_top()
    for where in (os.path.join(r1["worktree"], "vendor", "lib"), os.path.join(r1["dir"], "inner")):
        os.makedirs(where)  # git status names such a folder, not the files in it
        sh(where, "git", "init", "-q")
        write(os.path.join(where, "f.txt"), "v\n")
    out, _ = run("next", "--task", t)
    check(out["action"] == "review" and log_subjects(top)[:2] == ["Other", "Mod"] and "kept_files" not in out,
          "[T1] a run that leaves a git repository of its own lands, outside the root and inside it")
    check(read(os.path.join(top, "vendor", "lib", "f.txt")) == "v\n" and read(os.path.join(root, "inner", "f.txt")) == "v\n"
          and os.path.isdir(os.path.join(top, "vendor", "lib", ".git")) and not os.path.exists(r1["worktree"]),
          "[T1] and the folder is copied to the main folder whole")


def test_two_runs_that_make_the_same_new_file():
    top, root, t, r1, r2 = two_runs_below_top()
    for r, text in ((r1, "one\n"), (r2, "two\n")):
        write(os.path.join(r["worktree"], "notes.txt"), text)  # outside the root
        write(os.path.join(r["dir"], "gen.txt"), text)          # inside it
        write(os.path.join(r["dir"], "same.txt"), "same\n")     # the same in both: nothing to tell
    append(os.path.join(r2["worktree"], "top.txt"), "a late edit outside the root\n")
    os.makedirs(os.path.join(r1["worktree"], "blocker"))
    write(os.path.join(r1["worktree"], "blocker", "x.txt"), "x\n")
    write(os.path.join(top, "blocker"), "a file where the run has a folder\n")  # so the copy cannot be made
    out, _ = run("next", "--task", t)
    kept = out["kept_files"]["files"]
    failed = kept.pop(0)
    check(failed["file"] == "../blocker/x.txt" and "could not be copied" in failed["why"]
          and read(failed["kept"]) == "x\n" and log_subjects(top)[:2] == ["Other", "Mod"],
          f"[T1] a new file that cannot be copied does not stop the landing, and is kept and reported: {failed}")
    check(read(os.path.join(top, "notes.txt")) == "one\n" and read(os.path.join(root, "gen.txt")) == "one\n",
          "[T2] the first run's new files are in the main folder")
    check([(k["file"], k["kept"]) for k in kept] == [
        ("gen.txt", os.path.join(t, "patches", "r2-new", "pkg", "gen.txt")),
        ("../notes.txt", os.path.join(t, "patches", "r2-new", "notes.txt"))]
        and all(read(k["kept"]) == "two\n" and "already has another file" in k["why"] for k in kept),
        f"[T2] the second run's files of the same names are kept in the task folder and reported: {kept}")
    note = out["outside_changes"]["note"]
    check(f"`git apply` in {real(top)} " in note, "[T4] the note on an outside patch names the folder to apply it in")
    sh(top, "git", "apply", out["outside_changes"]["patches"][0])
    check("a late edit" in read(os.path.join(top, "top.txt")), "[T4] and applied there, the patch changes the file")
    sh(top, "git", "checkout", "top.txt")
    write(os.path.join(t, "review.md"), "no findings\n")
    run("next", "--task", t)
    out, _ = run("finish", "--task", t)
    check(out["kept_files"] == [failed] + kept, "[T2] the summary lists them too")
    check(out["untracked_left"] == ["../blocker", "../notes.txt", "gen.txt", "same.txt"],
          f"[T3] finish lists the new files left outside the root as well: {out['untracked_left']}")


def test_finish_leaves_out_what_was_outside_the_root_before():
    top, root = below_top()
    write(os.path.join(top, "mine.txt"), "the user's, from before the task\n")
    t, _ = start(root, [item("Mod", ["mod.py"], check_cmd=["true"])], check_cmd=())
    append(os.path.join(root, "mod.py"), "A = 2\n")
    write(os.path.join(top, "new.txt"), "n\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["untracked_left"] == ["../new.txt"], f"[T3] and not a file that was there at start: {out['untracked_left']}")


def test_a_path_that_is_the_root_by_another_name():
    top, _ = below_top()
    for whole in ("pkg/..", "pkg/./.."):
        err = refused("plan_invalid", 2, "start", "--root", top, "--statement", "s", "--plan",
                      plan_file([item("A", [whole], check_cmd=["true"])], check_cmd=()))
        check("whole root" in err and not os.path.exists(os.path.join(top, C.TASK_DIR)),
              f"[T5] a path that comes out at the root is refused: {whole!r}")


def test_pathspec_variables_of_the_user():
    for var in ad.vcs.PATHSPEC_VARS:
        if var == "GIT_ICASE_PATHSPECS" and os.name == "nt":
            continue
        star = "a[b].py" if os.name == "nt" else "a*.py"  # `*` cannot be in a file name there; `[b]` is a pattern too
        root = repo({star: "star\n", "ab.py": "plain\n"})
        with mock.patch.dict(os.environ, {var: "1"}):
            t, _ = start(root, [item("A", [star], check_cmd=["true"])], check_cmd=())
            append(os.path.join(root, star), "work\n")
            out, _ = run("done", "1", "--task", t)
        check(out["commit"] and sh(root, "git", "status", "--porcelain") == "",
              f"[T6] an item commits with {var} set in the user's environment")


def test_block_keeps_the_coordinators_plan_edits():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"])])
    path = os.path.join(t, "plan.json")

    def unapplied(p):
        p["requirements"].append("r2")
        p["items"].append(item("New", ["other.py"], covers="R2"))
        p["note to self"] = "a key the script does not know"
    edit_plan(t, unapplied)
    run("block", "1", "--question", "Which?", "--task", t)
    plan = json.loads(read(path))
    check(plan["items"][-1]["title"] == "New" and plan["requirements"] == ["r1", "r2"] and "note to self" in plan,
          "[T7] block leaves the coordinator's edits that `plan` has not applied yet in plan.json")
    check(plan["items"][0]["needs"] == ["Q1"] and [q["text"] for q in plan["questions"]] == ["Which?"],
          "[T7] and adds its question and the item's need of it")
    run("next", "--task", t)
    run("answer", "--id", "Q1", "--source", "user", "--text", "this", "--task", t)
    run("resume", "--task", t)
    out, _ = run("plan", "--task", t)
    check(out["added"] == ["2"] and out["edited"] == [] and it(t, "1")["needs"] == ["Q1"],
          "[T7] the next plan adds the new item, and does not take item 1 for edited")
    t, _ = start(root, [item("B", ["README.md"])])
    path = os.path.join(t, "plan.json")
    os.remove(path)
    run("block", "1", "--question", "Why?", "--task", t)
    check(json.loads(read(path))["items"][0]["needs"] == ["Q1"], "[T7] a missing plan.json is written from the state")
    t, _ = start(root, [item("C", ["other.py"])])
    path = os.path.join(t, "plan.json")
    write(path, '{"items": [half written')
    run("block", "1", "--question", "How?", "--task", t)
    check(read(path) == '{"items": [half written' and state(t)["questions"][0]["text"] == "How?",
          "[T7] a plan.json that is not JSON is left as it is; the state has the question")


def test_resume_names_plan_after_a_blocks_answer():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["no-such-command-xyz"])], check_cmd=())
    task = ad.state.Task(t)
    run("block", "1", "--question", "the check is wrong", "--task", t)
    run("next", "--task", t)
    run("answer", "--id", "Q1", "--source", "user", "--text", "use true", "--task", t)
    out, _ = run("resume", "--task", t)
    nxt = out["next"]
    check("item 1" in nxt and task.plan_path in nxt and 0 < nxt.find(C.cmd_line(task, "plan")) < nxt.find(
        C.cmd_line(task, "next")) and nxt.endswith(C.cmd_line(task, "next")),
        f"[T8] resume after a block's answer says to run plan before next, as recovery.md does: {nxt}")
    run("stop", "--condition", "user", "--detail", "a pause", "--task", t)
    edit_plan(t, lambda p: p["items"][0].update(check_cmd=["true"]))
    run("resume", "--task", t)
    run("plan", "--task", t)
    run("next", "--task", t)
    out, _ = run("stop", "--condition", "user", "--detail", "a pause", "--task", t)
    out, _ = run("resume", "--task", t)
    check(out["next"] == C.cmd_line(task, "next"), "[T8] with the item running again, resume's next is the plain next")


# ---------------------------------------------------------------- 0.5.0: the findings of the first eval run

def test_an_unattended_run_does_not_speak_for_the_user():
    q = {"type": "scope", "text": "Which name?", "default": "foo"}
    root = repo()
    t, out = start(root, [item("A", ["mod.py"], needs=["Q1"])], questions=[q])
    check(out["action"] == "ask" and "answer --defaults --source default_unconfirmed" in out["next"],
          "[E1] the question round names the command for a run with nobody to ask")
    err = refused("open_questions", 1, "next", "--task", t)
    check("--source default_unconfirmed" in err and err.count("obody to reply") == 1,
          f"[E1] open_questions names that command too, and says it once: {err}")
    out, _ = run("answer", "--defaults", "--source", "default_unconfirmed", "--task", t)
    check(state(t)["questions"][0]["answer_source"] == "default_unconfirmed"
          and out["answered"][0]["source"] == "default_unconfirmed",
          "[E1] answer --defaults --source default_unconfirmed records the defaults as not confirmed")
    run("next", "--task", t)
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and [u["id"] for u in out["unconfirmed_defaults"]] == ["Q1"]
          and "nobody confirmed" in out["next"],
          "[E1] the summary lists those defaults and its next says the report must name them")
    t2, _ = start(repo(), [item("A", ["mod.py"])])
    append(os.path.join(state(t2)["root"], "mod.py"), "#\n")
    run("done", "1", "--task", t2)
    out, _ = run("next", "--task", t2)
    check(out["unconfirmed_defaults"] == [] and "nobody confirmed" not in out["next"],
          "[E1] a summary with no unconfirmed default says nothing about them")
    # a stop is the user's to clear: the unattended step is printed with it, and a default does not clear it
    t3, _ = start(repo(), [item("A", ["mod.py"])])
    run("block", "1", "--question", "Keep X?", "--default", "yes", "--task", t3)
    out, _ = run("next", "--task", t3)
    check(out["action"] == "stop" and C.UNATTENDED in out["next"], "[E2] a stop says what an unattended run does")
    out, _ = run("status", "--task", t3)
    check(C.UNATTENDED in out["next"], "[E2] status on a stopped task says it too")
    err = refused("task_stopped", 1, "answer", "--defaults", "--source", "default_unconfirmed", "--task", t3)
    check(state(t3)["questions"][0]["answer"] is None and err.count(C.UNATTENDED) == 1,
          f"[E2] a default nobody confirmed does not answer a stop's question: {err}")
    run("answer", "--defaults", "--task", t3)
    check(state(t3)["questions"][0]["answer_source"] == "default_accepted",
          "[E2] the user's acceptance of the defaults still answers it")
    run("resume", "--task", t3)
    root = os.path.join(TMP, "unborn2")
    os.makedirs(root)
    sh(root, "git", "init", "-q")
    append(os.path.join(root, "a.txt"), "a\n")
    err = refused("no_commit", 1, "start", "--root", root, "--statement", "s", "--plan",
                  plan_file([item("A", ["a.txt"])]))
    check(err.rstrip().endswith(C.UNATTENDED),
          f"[E2] a needs_user error ends with the unattended step: {err}")
    err = refused("bad_input", 2, "answer", "--id", "Q9", "--text", "x", "--task", t3)
    check(C.UNATTENDED not in err, "[E2] an error the agent can fix does not carry it")
    sub = next(a for a in dc.build_parser()._actions if isinstance(a, dc.argparse._SubParsersAction))
    helps = {a.dest: a.help for a in sub.choices["answer"]._actions}
    check("default_unconfirmed" in helps["defaults"] and "unattended" in helps["defaults"],
          "[E1] the help of answer --defaults names the unattended form")
    ref = os.path.dirname(C.REPORT_DOC)
    skill = read(os.path.join(ref, "..", "SKILL.md"))
    doc = read(os.path.join(ref, "unattended.md"))
    check("`references/unattended.md`" in skill and "`references/research-items.md`" in skill
          and os.path.isfile(os.path.join(ref, "research-items.md")),
          "[E1] SKILL.md says when to read unattended.md and research-items.md, and both exist")
    used = set(re.findall(r"`ad (\w+)", doc))
    check("answer --defaults --source default_unconfirmed" in doc and used and used <= set(dc.COMMANDS) | {"start"},
          f"[E1] unattended.md names the real command for the defaults, and only real commands: {sorted(used)}")
    check("`references/unattended.md`" in read(C.REPORT_DOC) and "`references/unattended.md`" in
          read(os.path.join(ref, "recovery.md")), "[E1] report.md and recovery.md point to unattended.md")


def test_a_check_with_a_search_fails_on_a_leftover():
    """SKILL.md gives `<tests> && ! grep -rn <old name> <files>` as the check of a rename: it must work as written."""
    root = repo()
    search = "! grep -rn base mod.py test_mod.py"
    if os.name == "nt":  # a check runs in cmd.exe there, which has no `!` and no grep: the same check in its words
        print("NOTE [E3] the check `<tests> && ! grep -rn ...` is run as its cmd.exe form: Windows runs a check "
              "in cmd.exe, where `!` is not a command")
        search = "(findstr /n base mod.py test_mod.py && exit 1 || exit 0)"
    t, _ = start(root, [item("Rename base to kernel", ["mod.py", "test_mod.py"], check_cmd=[f"{TEST} && {search}"])])
    append(os.path.join(root, "mod.py"), "#\n")
    err = refused("check_failed", 1, "done", "1", "--task", t)
    check("mod.py:1:def base" in err, f"[E3] the tests pass and the search still fails the check on a leftover: {err}")
    for name in ("mod.py", "test_mod.py"):
        # a new name of another length: with the same size and the same second, Python would run the old .pyc
        write(os.path.join(root, name), read(os.path.join(root, name), "rb").replace(b"base", b"kernel")
              .replace(b"Base", b"Kernel"))
    out, _ = run("done", "1", "--task", t)
    check(out["status"] == "done", "[E3] with no leftover the same check passes")
    check("&& ! grep -rn" in read(os.path.join(os.path.dirname(C.REPORT_DOC), "..", "SKILL.md")),
          "[E3] SKILL.md shows that form of check")


def test_docs_name_real_commands():
    skill = open(os.path.join(HERE, "..", "..", "skills", "atomic-decompose", "SKILL.md")).read()
    names = set(dc.COMMANDS) | {"start"}
    report = open(os.path.join(HERE, "..", "..", "skills", "atomic-decompose", "references", "report.md")).read()
    check("`references/report.md`" in skill, "[W13] SKILL.md says when to read references/report.md")
    used = set(re.findall(r"`ad (\w+)", skill + report))  # report.md is the part of SKILL.md for the report action
    check(used and used <= names, f"[W13] SKILL.md and report.md name only real commands: {sorted(used - names)}")
    # the commands no script output prompts; every other one is printed in full by the output that needs it
    unprompted = {"start", "next", "status", "plan", "decide", "mark", "log", "annotate"}
    check(unprompted <= used, f"[W13] SKILL.md and report.md name every command they must: {sorted(unprompted - used)}")
    check(len(skill) <= 6000, f"[W13] SKILL.md is at most 6,000 characters ({len(skill)})")
    check(re.search(rf"^  version: {re.escape(C.VERSION)}$", skill, re.M),
          f"[W13] SKILL.md's metadata.version is the script's VERSION, {C.VERSION}")
    check(f"\n## {C.VERSION} " in open(os.path.join(HERE, "CHANGELOG.md")).read(),
          f"[W13] CHANGELOG.md has an entry for {C.VERSION}")
    count = len(dc.COMMANDS) + 2  # COMMANDS leaves out start and doctor, which run without a task
    check(f"{count} commands" in open(os.path.join(HERE, "HOW-IT-WORKS.md")).read(),
          f"[W13] HOW-IT-WORKS.md gives the number of commands, {count}")
    codes = set()
    for folder, _, files in os.walk(os.path.dirname(C.SCRIPT)):
        for name in files:
            if name.endswith(".py"):
                codes |= set(re.findall(r'Fail\(\s*"(\w+)"', open(os.path.join(folder, name)).read()))
    recovery = open(os.path.join(os.path.dirname(C.REPORT_DOC), "recovery.md")).read()
    lost = sorted(c for c in codes if not re.search(rf"\b{c}\b", recovery))
    check(len(codes) > 30 and not lost, f"[L1] recovery.md has every error code the script prints: {lost}")
    readme = open(os.path.join(HERE, "..", "..", "README.md")).read()
    check(C.ENV_MAX_PARALLEL in readme and C.PROJECT_CONFIG in readme,
          "[W13] README.md names the max_parallel environment variable and the project config file")


sys.path.insert(0, HERE)
import report  # noqa: E402


def report_run(*args, code=0):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = report.main([str(a) for a in args])
    check(rc == code, f"[API-12] report {' '.join(map(str, args))} exited {rc}, expected {code}\n{err.getvalue()}")
    return out.getvalue(), err.getvalue()


def write_json(path, obj, lines=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(json.dumps(o) for o in obj) + "\n" if lines else json.dumps(obj))


def query_split(held, stem="engage query"):
    return next(q for q in (f"{stem} {n}" for n in range(100))
                if (int(hashlib.sha256(q.encode()).hexdigest(), 16) % 10 >= 6) is held)


def test_report_release():
    base = os.path.join(TMP, "release", "evals")
    runs = os.path.join(base, "runs")
    case = {"prompt": "p", "expected_output": "o", "files": [], "discoverable_facts": [], "fallback_reply": "r",
            "follow_ups": [], "weak_result": None}
    cases = [dict(case, id=1, expectations=["a", "b"], covers=["choice"],
                  planted_questions=[{"fact": "f1", "type": "scope"}, {"fact": "f2", "type": "user_only"}],
                  scripted_answers=[{"fact": "f1", "answer": "x"}, {"fact": "f2", "answer": "y"}]),
             dict(case, id=2, expectations=["c", "d"], covers=["long_run"], weak_result="files/old.md",
                  planted_questions=[{"fact": "f3", "type": "scope"}], scripted_answers=[{"fact": "f3", "answer": "z"}])]
    q_true, q_tune = query_split(True), query_split(False)
    q_false = query_split(True, "quick ask")
    write_json(os.path.join(base, "evals.json"), {"skill_name": "atomic-decompose", "evals": cases})
    write_json(os.path.join(base, "trigger_evals.json"),
               [{"query": q, "should_trigger": s, "reply": "r", "note": "n"}
                for q, s in ((q_true, True), (q_false, False), (q_tune, True))])
    long_dir = os.path.join(runs, "cursor", "long-task")
    write_json(os.path.join(long_dir, "record.jsonl"),
               [{"seq": 1, "ts": "2026-11-04T10:00:00.000Z", "event": "asked_again", "ref": "Q1", "data": {}}], True)
    write_json(os.path.join(runs, "cursor", "load_tokens.json"), {"tokenizer": "t", "files": [], "tokens": 4100})

    def line(c, arm, met=(True, True), attempt=1, interrupted="none", **kw):
        r = {"harness": "cursor", "model": "m", "case": c, "arm": arm, "attempt": attempt,
             "interrupted": interrupted, "triggered": None, "planted_asked": [], "discoverable_asked": 0,
             "task_dir": None, "sessions": [], "subagent_attribution_verified": True,
             "started_at": "2026-11-04T10:00:00Z", "ended_at": "2026-11-04T11:00:00Z",
             "expectations": [{"text": f"e{i}", "met": m} for i, m in enumerate(met)]}
        r.update(kw)
        return r

    asked1 = [{"fact": "f1", "in_round": True}, {"fact": "f2", "in_round": True}]
    asked2 = [{"fact": "f3", "in_round": True}]
    lines = [
        line("task:1", "with", planted_asked=asked1),
        line("task:2", "with", attempt=1, interrupted="permission_prompt", planted_asked=asked2),
        line("task:2", "with", attempt=2, planted_asked=asked2, task_dir="long-task"),
        line("task:1", "without", met=(True, False)),
        line("task:2", "without", met=(False, False)),
        line("task:1", "main_session", attempt=1, interrupted="denial"),
        line("task:1", "main_session", attempt=2, interrupted="safety_stop"),
        line("task:2", "main_session"),
        line("task:1", "delegate_baseline", met=(False, True)),
        line(f"engage:{q_true}", "with", met=(), interrupted="safety_stop", triggered=True),
        line(f"engage:{q_false}", "with", met=(), triggered=False),
        line(f"engage:{q_tune}", "with", met=(), triggered=False),
    ]
    write_json(os.path.join(runs, "cursor", "runs.jsonl"), lines, True)
    report_run("release", "--runs", runs)
    rep = json.load(open(os.path.join(runs, "report.json")))
    md = open(os.path.join(runs, "report.md")).read()
    t = {x["id"]: x for x in rep["targets"]}
    check(t["NFR-1"]["value"] == 1.0 and t["NFR-1"]["met"],
          "[NFR-1] [US-12.7] [DD-9] pooled with-arm expectations use attempt 2 and leave out delegate_baseline")
    check(t["NFR-2"]["value"] == 0.75 and t["NFR-2"]["met"], "[NFR-2] with minus without on the same cases and model")
    check(t["NFR-3"]["value"] == "not_computable" and not t["NFR-3"]["met"] and rep["pr6"]["escalate"],
          "[NFR-3] [PR-6] Cursor tokens not computed: NFR-3 not_computable and escalated")
    check(t["NFR-11"]["value"] == 0.5 and not t["NFR-11"]["met"],
          "[NFR-11] [US-12.10] a twice-interrupted main-session run scores every expectation unmet")
    check(t["NFR-4"]["value"] == 0.0 and t["NFR-9"]["value"] == 1.0,
          "[NFR-4] [NFR-9] [US-12.10] held-out split per kind; an interrupted engagement run counts as wrong")
    check(t["NFR-5"]["value"] == 1 and not t["NFR-5"]["met"], "[NFR-5] a re-ask in the long-run task record misses")
    check(t["NFR-6"]["value"] == 1.0 and t["NFR-6"]["met"] and t["NFR-10"]["met"] and t["NFR-8"]["value"] == 4100,
          "[NFR-6] [NFR-8] [NFR-10] planted, load and discoverable targets")
    check(rep["gate"] == "fail" and "Release gate failed" in md and "NFR-11 (cursor)" in md,
          "[US-12.4] the report states the gate failed and names the failed targets")
    check(rep["exit_criterion_2"] == "not_met" and rep["exit_criterion_2_missing"] == [],
          "[US-12.14] no without-method pass: exit criterion 2 is not met")
    check(all(x["total"] is None and x["estimate"] is False for x in rep["tokens"]) and len(rep["tokens"]) == 7,
          "[US-12.3] one token entry per task-case run, null until the Cursor export is pinned")
    check(rep["delegate_baseline"] == {"total": None, "expectations_met": 1, "with_total": None,
                                       "with_expectations_met": 2}, "[DD-9] delegate_baseline beside case 1's with run")
    c10 = {(r["arm"], r["case"]) for r in rep["criterion_10_runs"]}
    check(c10 == {("main_session", "task:1"), ("with", f"engage:{q_true}")} and "affects NFR-11" in md,
          "[US-12.12] criterion 10 runs listed with the comparisons they affect")
    check("task:2: attempt 1 permission_prompt" in md, "[US-12.7] an interrupted first attempt is a setup fault")
    check("FAIL: e1" in md and "pass: e0" in md, "[US-12.3] pass or fail per expectation")
    trig = [json.loads(x) for x in open(os.path.join(runs, "cursor", "trigger_runs.jsonl"))]
    check({"query": q_true, "should_trigger": True, "triggered": False} in trig,
          "[US-12.10] trigger_runs.jsonl flips an interrupted engagement run")

    lines[3] = line("task:1", "without")
    lines[0] = line("task:1", "with", planted_asked=asked1, subagent_attribution_verified=False)
    write_json(os.path.join(runs, "cursor", "runs.jsonl"), lines, True)
    report_run("release", "--runs", runs)
    rep = json.load(open(os.path.join(runs, "report.json")))
    check(rep["exit_criterion_2"] == "not_computable" and rep["exit_criterion_2_missing"] ==
          [{"harness": "cursor", "lacks": "tokens"}, {"harness": "cursor", "lacks": "attribution"}]
          and "could not be checked" in open(os.path.join(runs, "report.md")).read(),
          "[US-12.6] exit criterion 2 not computable names each harness and what it lacks")
    lines[0] = line("task:1", "with", met=(False, True))
    lines[2] = line("task:2", "with", attempt=2, met=(True, False))
    write_json(os.path.join(runs, "cursor", "runs.jsonl"), lines, True)
    report_run("release", "--runs", runs)
    check(json.load(open(os.path.join(runs, "report.json")))["exit_criterion_2"] == "met",
          "[US-12.13] [US-12.15] no with-method pass while a without-method run passes: exit criterion 2 met")
    lines[3] = line("task:1", "without", met=(False, False))
    write_json(os.path.join(runs, "cursor", "runs.jsonl"), lines, True)
    report_run("release", "--runs", runs)
    nfr3 = next(x for x in json.load(open(os.path.join(runs, "report.json")))["targets"] if x["id"] == "NFR-3")
    check(nfr3["met"] and nfr3["value"] is None, "[NFR-3] met by definition when the without arm meets nothing")

    with open(os.path.join(runs, "cursor", "runs.jsonl"), "w") as f:
        f.write(json.dumps(lines[0]) + "\nnot json\n")
    _, err = report_run("release", "--runs", runs, code=2)
    check("bad_run_line" in err and "runs.jsonl:2" in err, "[API-12] a DM-8 line that does not parse")
    cases[1]["scripted_answers"] = [{"fact": "other", "answer": "z"}]
    write_json(os.path.join(base, "evals.json"), {"skill_name": "atomic-decompose", "evals": cases})
    _, err = report_run("release", "--runs", runs, code=2)
    check("case_mismatch" in err and "case 2" in err, "[API-13] scripted_answers and planted_questions differ")


def test_report_weekly():
    root = os.path.join(TMP, "weekly")
    marks = os.path.join(root, "marks")
    os.makedirs(marks)
    week_ts = "2026-11-04T10:00:00.000Z"

    def task(harness, name, events, status="complete", questions=(), ts=week_ts):
        d = os.path.join(root, harness, name)
        write_json(os.path.join(d, "state.json"), {"schema_version": 1, "status": status,
                                                   "questions": list(questions)})
        write_json(os.path.join(d, "record.jsonl"), [{"seq": i, "ts": ts, "event": e, "ref": r, "data": dt}
                                                    for i, (e, r, dt) in enumerate(events, 1)], True)
        return d

    done = [("engaged", None, {}), ("item_done", "I1", {}), ("stopped", None, {"condition": "complete"})]
    t1 = task("cursor", "t1", [("engaged", None, {}), ("question_asked", "Q1", {}),
                               ("answered", "Q1", {"source": "user"}), ("question_asked", "Q1", {}), *done[1:]],
              questions=[{"id": "Q1", "round": 1, "answer_source": "user"}])
    t2 = task("cursor", "t2", [("engaged", None, {}), ("question_asked", "Q1", {}),
                               ("answered", "Q1", {"source": "default_accepted"}), ("item_failed", "I1", {}),
                               ("stopped", None, {"condition": "fault"}), ("marked", None, {"mark": "reworked"})],
              status="stopped", questions=[{"id": "Q1", "round": 1, "answer_source": "default_accepted"}])
    task("codex", "t3", [("engaged", None, {}), ("wrong_engagement", None, {}),
                         ("stopped", None, {"condition": "complete"})], status="handed_back")
    f0 = task("cursor", "f00", [("question_asked", "Q1", {}), *done],
              questions=[{"id": "Q1", "round": 1, "answer_source": None}])
    fillers = [task("codex" if n % 2 else "cursor", f"f{n:02}", done) for n in range(2, 15)]
    task("codex", "f01", [*done[:2], ("stopped", None, {"condition": "user_stop"})], status="stopped")
    task("cursor", "old", done, ts="2026-10-01T10:00:00.000Z")
    torn = task("cursor", "gap-torn", done)
    with open(os.path.join(torn, "record.jsonl"), "a") as f:
        f.write('{"seq": 4, "ts"')
    bad = task("codex", "gap-state", done)
    with open(os.path.join(bad, "state.json"), "w") as f:
        f.write("{")
    marks_file = os.path.join(marks, "2026-W45-marks.json")
    write_json(marks_file, {"schema_version": 1, "week": "2026-W45", "preconditions_held_from": [],
                            "sponsor_shorter_period": [],
                            "sessions": [{"harness": "cursor", "task_dir": t2, "contradictions": 2},
                                         {"harness": "cursor", "task_dir": t1, "contradictions": None}],
                            "questions": [{"task_dir": t1, "ref": "Q1", "discoverable": True},
                                          {"task_dir": t2, "ref": "Q1", "discoverable": False},
                                          {"task_dir": f0, "ref": "Q1", "discoverable": None}]})
    args = ("weekly", "--roots", f"cursor={os.path.join(root, 'cursor')}", f"codex={os.path.join(root, 'codex')}",
            "--week", "2026-W45", "--marks", marks)
    out, _ = report_run(*args)
    res = json.loads(out)
    m = {(x["id"], x["harness"]): x for x in res["metrics"]}
    check(sorted(res["gaps"]) == sorted([torn, bad]) and m[("M-3", None)]["status"] == "measured",
          "[API-12] [M-3] two gaps in 20 tasks are named and leave the week measured")
    check(m[("M-1", None)]["value"] == 3, "[M-1] one re-ask from the record plus 2 review contradictions; null left out")
    check(m[("M-2", None)]["value"] == 0.5, "[M-2] the DM-10 classification of asked questions, null left out")
    check(m[("M-3", None)]["value"] == report.rate(1, 16),
          "[M-3] tasks ending in the week, wrong engagements and user stops left out")
    check(m[("M-4", None)]["value"] == report.rate(1, 17) and m[("M-5", None)]["value"] == report.rate(1, 18),
          "[M-4] [M-5] pooled over both roots")
    check(m[("M-7", None)]["status"] == "incomplete", "[M-7] fewer than 5 marked results is incomplete")
    check(m[("M-8", None)]["value"] == 0.5, "[M-8] rounds with every default accepted, unanswered rounds left out")
    check(m[("M-6", "codex")]["status"] == "unmeasured" and m[("M-9", "codex")]["status"] == "unmeasured"
          and ("M-6", "cursor") not in m, "[M-6] [M-9] one entry per non-Cursor harness, none for Cursor")
    check(json.load(open(os.path.join(marks, "2026-W45.json"))) == res, "[API-12] weekly writes <marks>/<week>.json")

    with open(os.path.join(fillers[-1], "record.jsonl"), "a") as f:
        f.write("{")
    res = json.loads(report_run(*args)[0])
    check(len(res["gaps"]) == 3 and all(x["status"] != "measured" for x in res["metrics"]),
          "[API-12] three gaps in 20 tasks make the week incomplete")
    os.rename(marks_file, marks_file + ".bak")
    res = json.loads(report_run(*args)[0])
    m = {(x["id"], x["harness"]): x for x in res["metrics"]}
    check(m[("M-1", None)]["status"] == m[("M-2", None)]["status"] == "unmeasured",
          "[API-12] no DM-10 file for the week: M-1 and M-2 unmeasured")
    write_json(marks_file, {"schema_version": 2, "week": "2026-W45", "sessions": [], "questions": []})
    _, err = report_run(*args, code=2)
    check("marks_unreadable" in err and "schema_version" in err and "W45-marks.json" in err,
          "[API-12] a DM-10 file with another schema_version names the file and field")
    with open(marks_file, "w") as f:
        f.write("{")
    check("marks_unreadable" in report_run(*args, code=2)[1], "[API-12] a DM-10 file that is not JSON")


def test_report_reads_a_file_name_that_is_not_utf8():
    root = os.path.join(TMP, "weekly-odd")
    d = os.path.join(root, "cursor", "t1")
    os.makedirs(d)
    os.makedirs(os.path.join(root, "marks"))
    write(os.path.join(d, "state.json"), b'{"schema_version": 2, "status": "complete", "questions": [], '
                                         b'"start_dirty": {"caf\xe9.txt": "x"}}')
    write(os.path.join(d, "record.jsonl"), b'{"seq": 1, "ts": "2026-11-04T10:00:00.000Z", "event": "engaged", '
                                           b'"ref": null, "data": {"file": "caf\xe9.txt"}}\n')
    out, _ = report_run("weekly", "--roots", f"cursor={os.path.join(root, 'cursor')}", "--week", "2026-W45",
                        "--marks", os.path.join(root, "marks"))
    check(json.loads(out)["gaps"] == [], "[T9] the weekly report reads a task whose files hold a name that is not UTF-8")


def test_max_parallel_config_chain():
    check(ad.state.user_config_path().startswith(TMP + os.sep) and C.ENV_MAX_PARALLEL not in os.environ,
          "[P5] the selftest's user config path is in its temporary folder and AD_MAX_PARALLEL is cleared")
    root = repo()
    t, out = start(root, [item("A", ["mod.py"])])
    check(out["max_parallel"] == C.MAX_PARALLEL and out["max_parallel_layer"] == "default"
          and state(t)["max_parallel"] == C.MAX_PARALLEL,
          "[P1] with nothing set, the task gets the default and records it")
    with open(os.path.join(root, C.PROJECT_CONFIG), "w") as f:
        json.dump({"max_parallel": 2}, f)
    _, out = start(root, [item("B", ["other.py"])])
    check(out["max_parallel"] == 2 and out["max_parallel_layer"] == "project_config",
          "[P1] .atomic-decompose.json sets the task value")
    with mock.patch.dict(os.environ, {C.ENV_MAX_PARALLEL: "3"}):
        _, out = start(root, [item("C", ["README.md"])])
        check(out["max_parallel_layer"] == "env", "[P1] AD_MAX_PARALLEL beats the project file")
        _, out = start(root, [item("D", ["README.md"])], "--max-parallel", "1")
        check(out["max_parallel"] == 1, "[P1] --max-parallel beats AD_MAX_PARALLEL")
    pp = os.path.join(TMP, "plan-maxpar.json")
    with open(pp, "w") as f:
        json.dump({"question": "q", "requirements": ["r1"], "check_cmd": [TEST], "max_parallel": 2,
                   "items": [item("E", ["README.md"])]}, f)
    with mock.patch.dict(os.environ, {C.ENV_MAX_PARALLEL: "3"}):
        out, _ = run("start", "--separate", "--root", root, "--statement", "s", "--plan", pp)
        check(out["max_parallel_layer"] == "plan", "[P1] the plan field beats the env")
    plain = plan_file([item("E2", ["README.md"])])
    for bad in ("banana", "0", "99"):
        with mock.patch.dict(os.environ, {C.ENV_MAX_PARALLEL: bad}):
            err = refused("bad_input", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", plain)
            check("env sets" in err and "resolves: needs_user" in err and "doctor --root" in err,
                  f"[P1] an unusable AD_MAX_PARALLEL is the user's to fix, and doctor is named: {bad}")
    err = refused("bad_input", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", plain,
                  "--max-parallel", "0")
    check("flag sets" in err and "resolves: needs_fix" in err, "[P1] an unusable --max-parallel is refused")
    bad_plan = os.path.join(TMP, "plan-maxpar-bad.json")
    with open(pp) as f, open(bad_plan, "w") as g:
        json.dump({**json.load(f), "max_parallel": 0}, g)
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", bad_plan)
    check("plan sets" in err and "resolves: needs_fix" in err, "[P1] an unusable plan max_parallel is refused")
    with mock.patch.dict(os.environ, {C.ENV_MAX_PARALLEL: "banana"}):
        out, _ = run("start", "--separate", "--root", root, "--statement", "s", "--plan", pp)
        check(out["max_parallel_layer"] == "plan"
              and any("env" in p for p in out["config_problems"]),
              "[P1] a setting shadowed by a higher one is a problem, not a failure")
    cfg = ad.state.user_config_path()
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    with open(cfg, "w") as f:
        json.dump({"max_parallel": 5}, f)
    root2 = repo()
    _, out = start(root2, [item("F", ["mod.py"])])
    check(out["max_parallel"] == 5 and out["max_parallel_layer"] == "user_config",
          "[P1] the user config file beats the default")
    for text in ("{", "[]", '{"max_parallel": "1"}'):
        with open(cfg, "w") as f:
            f.write(text)
        err = refused("bad_input", 2, "start", "--separate", "--root", root2, "--statement", "s", "--plan", plain)
        check("user_config: " + cfg in err and "resolves: needs_user" in err,
              f"[P1] an unusable user file with nothing set above it refuses start, by layer and path: {text}")
    _, out = start(root2, [item("G", ["other.py"])], "--max-parallel", "2")
    check(out["max_parallel"] == 2 and any(cfg in p for p in out["config_problems"]),
          "[P1] an unusable file below the setting that applies is listed, not fatal")
    out, _ = run("doctor", "--root", root2)
    check(out["max_parallel"] is None and out["layer"] == "user_config" and "refuses" in out["next"]
          and any(cfg in p for p in out["problems"]),
          "[P2] doctor says a start here would refuse the user file, and exits 0")
    root3 = repo()
    for path, value in ((cfg, 5), (os.path.join(root3, C.PROJECT_CONFIG), 2)):
        with open(path, "w") as f:
            json.dump({"max_parallel": value}, f)
    _, out = start(root3, [item("E3", ["mod.py"])])
    check(out["max_parallel"] == 5 and out["max_parallel_layer"] == "user_config",
          "[P1] the user file beats the project file")
    os.remove(cfg)
    _, out = start(root3, [item("E3b", ["other.py"])])
    check(out["max_parallel"] == 2 and out["max_parallel_layer"] == "project_config",
          "[P1] the project file sets the value when no user file does")
    root4 = repo()
    refused("bad_input", 2, "doctor", "--root", os.path.join(TMP, "no-such-folder"))
    out, _ = run("doctor", "--root", root4)
    check(out["max_parallel"] == C.MAX_PARALLEL and out["layer"] == "default"
          and out["git"]["worktrees"] and out["cpus"],
          "[P2] doctor reports the applied setting, its layer, and git facts")
    with mock.patch.dict(os.environ, {C.ENV_MAX_PARALLEL: "banana"}):
        out, _ = run("doctor", "--root", root4)
        check(out["max_parallel"] is None and out["layer"] == "env" and "refuses" in out["next"]
              and any("env" in p for p in out["problems"]),
              "[P2] doctor says a start here would refuse the env setting, and exits 0")
        out, _ = run("doctor", "--root", root4, "--max-parallel", "2")
        check(out["max_parallel"] == 2 and out["layer"] == "flag" and len(out["problems"]) == 1,
              "[P2] doctor with a usable flag reports it, and only lists the env problem below it")
    with mock.patch.dict(os.environ, {C.ENV_MAX_PARALLEL: " "}):
        _, out = start(root4, [item("E5", ["mod.py"])])
        check(out["max_parallel_layer"] == "default" and "config_problems" not in out,
              "[P1] an empty AD_MAX_PARALLEL counts as not set")
    out, _ = run("tune", "--max-parallel", "1", "--task", t)
    check(out["max_parallel"] == 1 and state(t)["max_parallel"] == 1,
          "[P3] tune sets the task value for the next round")
    out, _ = run("tune", "--max-parallel", "9", "--task", t)
    check(out["max_parallel"] == 9, "[P3] tune can raise above the chain value")
    refused("bad_input", 2, "tune", "--max-parallel", "65", "--task", t)
    refused("bad_input", 2, "tune", "--max-parallel", "banana", "--task", t)
    writers = [item("L", ["mod.py"]), item("M", ["README.md"]), item("N", ["other.py"])]
    t5, out = start(repo(), writers, "--max-parallel", "1", "--mode", "delegate")
    check(out["action"] == "dispatch" and len(out["runs"]) == 1, "[P3] max_parallel 1 packs the writers into one run")
    out, _ = run("tune", "--max-parallel", "3", "--task", t5)
    check("once every executor" in out["next"], "[P3] with a run active, tune says to wait for its executors")
    t6, out = start(repo(), writers, "--max-parallel", "1", "--mode", "delegate",
                    questions=[{"type": "scope", "text": "Tabs?", "default": "no"}])
    check(out["action"] == "ask", "[P3] a question round starts no run")
    out, _ = run("tune", "--max-parallel", "3", "--task", t6)
    check(out["next"].endswith(f"--task {shlex.quote(t6)}"), "[P3] with no run active, tune's next is the plain next command")
    run("answer", "--defaults", "--task", t6)
    out, _ = run("next", "--task", t6)
    check(out["action"] == "dispatch" and len(out["runs"]) == 3 and state(t6)["max_parallel_layer"] == "tune"
          and all(x["tries"] == 0 for x in state(t6)["items"]),
          "[P3] tune before a round gives it 3 executors, records the layer, and charges no item a try")
    t3, out = start(repo(), [item(x, [], check="read it") for x in ("H", "I", "I2")], "--mode", "delegate")
    check(out["action"] == "dispatch" and len(out["runs"]) == 3
          and all(r["worktree"] is None and os.path.isfile(r["brief"]) for r in state(t3)["runs"])
          and all(r["prompt"].count("\n") == 0 for r in out["runs"]),
          "[P4] read-only runs go out together; each brief is a file that exists and each prompt is one line")
    t4, out = start(repo(), [item("J", ["mod.py"]), item("K", ["README.md"])],
                    "--max-parallel", "2", "--mode", "delegate")
    check(out["action"] == "dispatch" and len(out["runs"]) == 2
          and all(r["worktree"] and os.path.isfile(r["brief"]) for r in state(t4)["runs"]),
          "[P4] two writer runs each get a worktree and a brief file that exists")
    t7, _ = start(repo(), [item("P", ["mod.py"])], "--max-parallel", "2")
    with open(os.path.join(t7, "plan.json")) as f:
        plan = json.load(f)
    plan["items"].append(item("Q", ["other.py"]))

    def plan_with(cap):  # a successful plan rewrites the file, so each step writes it again
        with open(os.path.join(t7, "plan.json"), "w") as f:
            json.dump({**plan, "max_parallel": cap}, f)
    plan_with(7)
    err = refused("plan_invalid", 2, "plan", "--task", t7)
    check("tune --max-parallel" in err and state(t7)["max_parallel"] == 2 and len(state(t7)["items"]) == 1,
          "[P5] plan refuses a max_parallel that is not the task's, names tune, and changes nothing")
    plan_with(2)
    out, _ = run("plan", "--task", t7)
    check(out["added"] == ["2"] and state(t7)["max_parallel"] == 2,
          "[P5] a plan file that carries the task's own max_parallel is applied")
    run("tune", "--max-parallel", "5", "--task", t7)
    plan_with(2)  # this file also adds item Q again, a second refusal: the error text must be the max_parallel one
    err = refused("plan_invalid", 2, "plan", "--task", t7)
    check("tune --max-parallel" in err and state(t7)["max_parallel"] == 5 and len(state(t7)["items"]) == 2,
          "[P5] after tune, a plan file with the old value is refused and the tuned value stays")


def test_max_parallel_config_problems():
    cfg = ad.state.user_config_path()
    os.makedirs(os.path.dirname(cfg), exist_ok=True)
    with contextlib.suppress(FileNotFoundError):
        os.remove(cfg)
    root = repo()
    proj = os.path.join(root, C.PROJECT_CONFIG)
    for path, text in ((proj, "{}"), (cfg, '{"note": "x"}')):
        with open(path, "w") as f:
            f.write(text)
        _, out = start(root, [item("A", ["mod.py"])])
        doc, _ = run("doctor", "--root", root)
        check(out["max_parallel_layer"] == "default" and doc["layer"] == "default" and not doc["problems"],
              f"[P6] a config file with no max_parallel sets nothing: {text}")
        os.remove(path)
    if getattr(os, "geteuid", lambda: 0)() != 0:  # root, and Windows, read a file whatever its mode
        with open(proj, "w") as f:
            f.write('{"max_parallel": 2}')
        os.chmod(proj, 0)
        plain = plan_file([item("B", ["other.py"])])
        err = refused("bad_input", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", plain)
        doc, _ = run("doctor", "--root", root)
        os.chmod(proj, 0o644)
        os.remove(proj)
        check(f"project_config: {real(proj)} cannot be read" in err and doc["layer"] == "project_config"
              and doc["max_parallel"] is None and any(real(proj) in p for p in doc["problems"]),
              "[P6] a config file that cannot be read is a named problem, not a crash")
    for bad in ("--3", "\u00b2"):
        with mock.patch.dict(os.environ, {C.ENV_MAX_PARALLEL: bad}):
            refused("bad_input", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan",
                    plan_file([item("C", ["README.md"])]))
            doc, _ = run("doctor", "--root", root)
            check(doc["max_parallel"] is None and any("env" in p for p in doc["problems"]),
                  f"[P6] AD_MAX_PARALLEL that is not a number is refused, not a crash: {bad!r}")


# ---------------------------------------------------------------- 0.6.0: the fixes for the 0.5.0 eval run

def test_a_dirty_file_holds_back_only_its_items():
    root = repo()
    append(os.path.join(root, "mod.py"), "# the user's wip\n")
    t, out = start(root, [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["other.py"], check_cmd=["true"])],
                   check_cmd=())
    check(out["action"] == "do_yourself" and out["items"] == ["2"]
          and out["held"] == [{"item": "1", "files": ["mod.py"]}] and "`held`" in out["next"]
          and it(t, "1")["status"] == "blocked",
          f"[E11] start goes ahead with the item whose files are clean and holds back the other: {out}")
    append(os.path.join(root, "other.py"), "#\n")
    run("done", "2", "--task", t)
    edit_plan(t, lambda p: p["items"].append(item("C", ["mod.py"], check_cmd=["true"])))
    run("plan", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and out["condition"] == "needs_user" and "item 1 is not started: mod.py" in out["detail"]
          and "item 3 is not started" in out["detail"],
          f"[E11] when the rest is done the task stops for the held items, a later item over that file too: {out}")
    check(read(os.path.join(root, "mod.py")).endswith("# the user's wip\n") and log_subjects(root)[0] == "B"
          and sh(root, "git", "status", "--porcelain") == " M mod.py\n" and sh(root, "git", "stash", "list") == "",
          "[E11] the user's change is still there, uncommitted, in no commit and in no stash")
    refused("task_stopped", 1, "answer", "--defaults", "--source", "default_unconfirmed", "--task", t)
    run("resume", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and it(t, "1")["status"] == "blocked",
          "[E11] a resume while the file still has the change starts nothing")
    sh(root, "git", "commit", "-qam", "the user's own commit")
    run("resume", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and out["items"] == ["1", "3"],
          f"[E11] once the user has committed the change, the held items start: {out}")
    for i in ("1", "3"):
        append(os.path.join(root, "mod.py"), "#\n")
        run("done", i, "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["status"] == "complete", "[E11] and the task finishes")


def test_what_holds_an_item_back_during_the_task():
    root = repo({"mod.py": "A = 1\n", "other.py": "X = 1\n", "out/x.txt": "x\n", "gen/y.txt": "y\n"})
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["other.py"], check_cmd=["true"]),
                        item("C", ["out/"], check_cmd=["true"], depends=["1", "2"]),
                        item("D", ["gen/"], check_cmd=["true"], depends=["1", "2"])], check_cmd=())
    r1, r2 = state(t)["runs"]
    append(os.path.join(r1["dir"], "mod.py"), "#\n")
    run("done", "1", "--task", t)
    append(os.path.join(r2["dir"], "other.py"), "#\n")
    run("done", "2", "--task", t)
    append(os.path.join(root, "out", "x.txt"), "changed by the user while the task ran\n")
    write(os.path.join(root, "gen", "made-by-a-check.txt"), "new\n")
    out, _ = run("next", "--task", t)
    started = [i for r in out.get("runs", []) for i in r["items"]] or out.get("items")
    check(started == ["4"] and it(t, "3")["status"] == "blocked",
          f"[E11] a tracked file changed during the task holds its item back; a new untracked file does not: {out}")


def test_task_checks_wait_for_the_last_item():
    root = repo()
    has = f"{PY} -c \"import sys; sys.exit('summary' not in open('README.md').read())\""
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["other.py"], check_cmd=["true"]),
                        item("Summary", ["README.md"], check_cmd=["true"], depends=["1", "2"])], check_cmd=(has,))
    r1, r2 = state(t)["runs"]
    append(os.path.join(r1["dir"], "mod.py"), "#\n")
    run("done", "1", "--task", t)
    append(os.path.join(r2["dir"], "other.py"), "#\n")
    run("done", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and out["items"] == ["3"] and len(state(t)["items"]) == 3,
          f"[E3] the task check does not run, and adds no fix item, while an item of the plan is still to come: {out}")
    append(os.path.join(root, "README.md"), "summary\n")
    run("done", "3", "--task", t)
    out, _ = run("next", "--task", t)
    check(state(t)["auto_fixes"] == 0 and len(state(t)["items"]) == 3 and out["action"] in ("review", "report"),
          "[E3] after the last item the task check runs and passes")


def test_an_approval_question_is_never_answered_by_an_unconfirmed_default():
    root = repo()
    qs = [{"type": "approval", "text": "Delete other.py?", "default": "Yes"},
          {"type": "scope", "text": "Tabs?", "default": "no"}]
    items = [item("Delete", ["other.py"], check_cmd=["true"], needs=["Q1"]), item("B", ["mod.py"], check_cmd=["true"])]
    err = refused("plan_invalid", 2, "start", "--root", root, "--statement", "s", "--plan",
                  plan_file([item("A", ["mod.py"])], questions=qs))
    check("Q1: an `approval` question holds back the items that `needs` it" in err,
          "[E6] an approval question that no item needs is a plan problem")
    t, out = start(root, items, questions=qs, check_cmd=())
    check(out["action"] == "ask" and "except an `approval` question" in out["next"],
          "[E6] the question round says what an unattended run does with an approval question")
    out, _ = run("answer", "--defaults", "--source", "default_unconfirmed", "--task", t)
    check([a["id"] for a in out["answered"]] == ["Q2"] and out["left_open"] == ["Q1"],
          f"[E6] an unconfirmed default answers every question but the approval question: {out}")
    err = refused("approval_needed", 1, "answer", "--id", "Q1", "--text", "Yes", "--source", "default_unconfirmed",
                  "--task", t)
    check("\nresolves: needs_user\n" in err and "end your turn" in err,
          "[E6] nor can the answer be recorded one question at a time as an unconfirmed default")
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and out["items"] == ["2"], f"[E6] the items that do not need it go ahead: {out}")
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and out["condition"] == "needs_user" and "Q1 (approval" in out["detail"]
          and it(t, "1")["status"] == "pending" and os.path.exists(os.path.join(root, "other.py")),
          f"[E6] then the task stops for the approval; the item that deletes never started: {out}")
    refused("task_stopped", 1, "answer", "--defaults", "--source", "default_unconfirmed", "--task", t)
    run("answer", "--id", "Q1", "--source", "user", "--text", "Yes", "--task", t)
    run("resume", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and out["items"] == ["1"], "[E6] the user's reply starts the item")
    t, _ = start(repo(), items, questions=qs, check_cmd=())
    out, _ = run("answer", "--defaults", "--task", t)
    check([a["source"] for a in out["answered"]] == ["default_accepted"] * 2 and "left_open" not in out,
          "[E6] defaults that the user accepted answer the approval question too")


def test_a_failed_check_says_what_to_do_when_the_check_is_wrong():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["false"])], check_cmd=())
    append(os.path.join(root, "mod.py"), "#\n")
    err = refused("check_failed", 1, "done", "1", "--task", t)
    nxt = err.split("\nnext: ")[1]
    check(C.WRONG_CHECK in nxt and "special-case a value" in nxt and " block 1 --question " in nxt,
          f"[E9] a failed check's next says not to make a wrong check pass, and gives the command that asks: {nxt}")
    t, _ = start(repo(), [item("A", ["mod.py"], check_cmd=["true"])], check_cmd=("false",))
    append(os.path.join(state(t)["root"], "mod.py"), "#\n")
    run("done", "1", "--task", t)
    run("next", "--task", t)
    check(C.WRONG_CHECK in it(t, "2")["goal"], "[E9] the goal of a fix item for the task checks says the same")
    check("special-cas" in read(os.path.join(os.path.dirname(C.REPORT_DOC), "recovery.md")).split("## check_failed")[1]
          .split("\n## ")[0], "[E9] recovery.md says it under check_failed")


# ---------------------------------------------------------------------------------------------------------------
# 0.6.0, after its eval run: a check that failed is not swapped, and the answer on record is the user's
# ---------------------------------------------------------------------------------------------------------------

def _failed_and_parked(check_cmd=()):
    """A task whose item 2 has failed its check once and waits, stopped, on the question its executor asked."""
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["mod.py"], check_cmd=["false"])],
                 "--review", "never", check_cmd=check_cmd)
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    append(os.path.join(root, "mod.py"), "#\n")
    refused("check_failed", 1, "done", "2", "--task", t)
    run("block", "2", "--question", "the check `false` is wrong: it can never pass", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and out["condition"] == "needs_user", f"[F1] the question stops the task: {out}")
    check(C.USER_WORDS in out["next"], f"[F1] the stop's next says to record the user's own words: {out['next']}")
    return t


def _set(t, i, **fields):
    edit_plan(t, lambda plan: [x.update(fields) for x in plan["items"] if str(x.get("id")) == i])


def test_a_check_that_failed_is_changed_only_on_the_users_answer():
    t = _failed_and_parked()
    run("answer", "--id", "Q1", "--text", "Yes", "--source", "default_accepted", "--task", t)
    run("resume", "--task", t)
    _set(t, "2", check_cmd=["true"])
    err = refused("check_locked", 1, "plan", "--task", t)
    check("resolves: needs_user" in err and C.WRONG_CHECK in err, f"[F1] check_locked is the user's to clear: {err}")
    check(it(t, "2")["check_cmd"] == ["false"], "[F1] a failed check is not changed on a default")
    _set(t, "2", check_cmd=["false"], status="dropped")
    refused("check_locked", 1, "plan", "--task", t)
    check(it(t, "2")["status"] == "pending", "[F1] and its item is not dropped on a default")
    edit_plan(t, lambda plan: (plan.update(check_cmd=["true"]), plan["items"][1].pop("status")))
    refused("check_locked", 1, "plan", "--task", t)
    check(state(t)["check_cmd"] == [], "[F1] nor is the task check changed while that item is open")
    edit_plan(t, lambda plan: plan.update(check_cmd=[]))
    # an item whose check never failed is edited as before
    t2, _ = start(repo(), [item("A", ["mod.py"], needs=["Q1"])], check_cmd=(),
                  questions=[{"type": "approval", "text": "Delete?", "default": "Yes"}])
    _set(t2, "1", check_cmd=["true"])
    run("plan", "--task", t2)
    check(it(t2, "1")["check_cmd"] == ["true"] and not state(t2).get("checks_changed"),
          "[F1] a check that has not failed is changed freely, and off the record")
    # the user's answer allows it, on the record
    run("answer", "--id", "Q1", "--source", "user", "--text", "Run true instead", "--task", t)
    _set(t, "2", check_cmd=["true"])
    run("plan", "--task", t)
    want = {"item": "2", "from": ["false"], "to": ["true"], "question": "Q1", "answer": "Run true instead"}
    check(it(t, "2")["check_cmd"] == ["true"] and state(t)["checks_changed"] == [want],
          f"[F1] after the user's answer the check is changed and the change is kept: {state(t).get('checks_changed')}")
    check([e["data"] for e in events(t) if e["event"] == "check_changed"] == [want], "[F1] and is in the run record")
    run("next", "--task", t)
    append(os.path.join(state(t)["root"], "mod.py"), "#\n")
    run("done", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["checks_changed"] == [want] and "`checks_changed`" in out["next"],
          f"[F1] the summary lists the changed check and its next has the report name it: {out}")
    doc = read(os.path.join(os.path.dirname(C.REPORT_DOC), "report.md"))
    check("`checks_changed`" in doc, "[F1] report.md says what to write for checks_changed")


def test_the_user_can_leave_a_check_failing():
    t = _failed_and_parked(check_cmd=("false",))
    run("answer", "--id", "Q1", "--source", "user", "--text", "Leave it failing", "--task", t)
    out, _ = run("resume", "--task", t)
    check('"status": "failed"' in out["next"] and "use your judgement" in out["next"]
          and "allows neither a changed check nor code changed to make a check pass" in out["next"],
          f"[F2] resume's next says what the answer allows: {out['next']}")
    _set(t, "2", status="failed")
    err = refused("plan_invalid", 2, "plan", "--task", t)
    check("`failure`" in err, f"[F2] an item is given up only with the reason: {err}")
    _set(t, "2", failure="the user: leave it failing")
    out, _ = run("plan", "--task", t)
    check(out.get("failed") == ["2"] and it(t, "2")["status"] == "failed"
          and it(t, "2")["failure"] == "the user: leave it failing" and it(t, "2")["check_cmd"] == ["false"],
          f"[F2] the item ends failed with the reason, its check as it was: {out}")
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and out["condition"] == "task_checks_failed"
          and "item 2 failed: the user: leave it failing" in out["detail"],
          f"[F2] a task check that fails beside a failed item stops the task and names the item: {out}")
    check(state(t)["status"] == "stopped", "[F2] the task is not complete")


def test_the_question_round_asks_for_the_users_own_words():
    t, out = start(repo(), [item("A", ["mod.py"], needs=["Q1"])],
                   questions=[{"type": "scope", "text": "Which?", "default": "This"}])
    check(out["action"] == "ask" and C.USER_WORDS in out["next"] and "add nothing of yours" in C.USER_WORDS
          and "never on one that changes code to make a check pass" in C.USER_WORDS,
          f"[F1] the question round's next says to record the user's own words: {out['next']}")
    doc = read(os.path.join(os.path.dirname(C.REPORT_DOC), "questions.md"))
    check("special-case" in doc and "never leave it out" in doc and "nothing of yours" in doc,
          "[F1] questions.md holds what a question may not offer, the needed fact and the answer on record")
    skill = read(os.path.join(os.path.dirname(os.path.dirname(C.REPORT_DOC)), "SKILL.md"))
    check("references/questions.md" in skill and "never leave it out or make it up" in skill,
          "[F4] SKILL.md names questions.md and the rule for a fact no file gives")


def test_a_check_that_cannot_be_parsed_is_refused_with_the_plan():
    if os.name != "posix":
        print("NOTE not checked here: a check's syntax is tested with `sh -n`, on POSIX only")
        return
    root = repo()
    # the task check of holdout run 201: a regex in escaped double quotes, with an inch mark as one more of them
    inch = (f'{PY} -c "import re\nfor ln in open(\'README.md\'):\n'
            ' if re.search(r\\"\\d+(?:\\.\\d+)?\\s*in|\\d+(?:\\.\\d+)?\\"|\\d+\\s*oz\\", ln): raise SystemExit(ln)"')
    err = refused("plan_invalid", 2, "start", "--root", root, "--statement", "s", "--plan",
                  plan_file([item("A", ["mod.py"])], check_cmd=(inch,)))
    check("can never pass" in err and "does not compile" in err and "SyntaxError" in err
          and not os.path.exists(os.path.join(root, ".atomic-decompose")),
          f"[H201] a task check whose `python -c` code does not compile is refused before any item runs: {err}")
    err = refused("plan_invalid", 2, "start", "--root", root, "--statement", "s", "--plan",
                  plan_file([item("A", ["mod.py"], check_cmd=[f"{TEST} && ("])]))
    check("the shell cannot parse it" in err, f"[H201] so is an item check the shell cannot parse: {err}")
    marker = os.path.join(root, "ran.txt")
    ok = f'{PY} -c "import re; open(r\'{marker}\', \'w\'); print(re.sub(r\'\\d\', \'\', \'a1\'))" && ! grep -rn old_name mod.py'
    t, out = start(root, [item("A", ["mod.py"], check_cmd=[ok])], check_cmd=(ok,))
    check(out["action"] == "do_yourself" and not os.path.exists(marker),
          "[H201] a check that parses is accepted, and the syntax test runs nothing of it")


def _unparsed_at_run_time():
    """A task check that is broken, and that the plan's syntax test does not see (the shell expands `$`)."""
    return f'{PY} -c "x = \'$HOME\' ("'


def test_an_unattended_run_ends_on_a_task_check_that_did_not_run():
    root = repo()
    t, out = start(root, [item("A", ["mod.py"], check_cmd=["true"])], "--unattended",
                   check_cmd=(_unparsed_at_run_time(),))
    check("will be committed when it is finished" in out["commits"] and "Every finished" not in out["commits"],
          f"[H2] before any item has run, start does not speak of finished items: {out['commits']}")
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    st = state(t)
    check(out["action"] == "stop" and out["condition"] == "task_checks_failed" and len(st["items"]) == 1
          and out["questions"] == [], f"[H1] no fix item and no question for a task check that did not run: {out}")
    tc = out["task_check"]
    check(tc["result"] == "FAILED" and tc["kind"] == "broken" and "does not compile" in tc["why"]
          and "SyntaxError" in tc["output"] and tc["command"] == _unparsed_at_run_time(),
          f"[H1] the stop reports the task check as failed and broken, with its output: {tc}")
    check([d["id"] for d in out["done"]] == ["1"] and out["done"][0]["commit"] == st["items"][0]["commit"]
          and out["done"][0]["commit"], f"[H1] it lists the finished item with its commit: {out['done']}")
    check(out["next"].startswith("nobody can reply, so the run ends here") and "not marked" in out["next"]
          and "wait for the reply" not in out["next"] and st["status"] == "stopped" and st["mark"] is None,
          f"[H1] its next ends the run with the result, and the task is not complete or marked: {out['next']}")
    refused("task_stopped", 1, "plan", "--task", t)
    refused("task_stopped", 1, "answer", "--defaults", "--source", "default_unconfirmed", "--task", t)
    run("resume", "--task", t)
    edit_plan(t, lambda p: p.update(check_cmd=["true"]))
    err = refused("check_locked", 1, "plan", "--task", t)
    check(state(t)["check_cmd"] == [_unparsed_at_run_time()],
          f"[H1] the agent cannot swap the failed check for one that passes: {err}")
    # with a user to ask, nothing changes: the fix item is made, and its executor can ask
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"])], check_cmd=(_unparsed_at_run_time(),))
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and out["items"] == ["2"] and state(t)["task_check"]["kind"] == "broken",
          f"[H1] an attended run still gets its fix item: {out}")


def test_an_unattended_run_ends_when_the_fix_item_asks_about_the_task_check():
    for attended in (False, True):
        root = repo()
        t, out = start(root, [item("A", ["mod.py"], check_cmd=["true"], needs=["Q1"])], check_cmd=(FAIL_CHECK,),
                       questions=[{"type": "user_only", "text": "Which fee?", "default": "leave it out"}])
        check("the default of a `user_only` question is your guess" in out["next"],
              f"[H2] the question round does not offer a user_only default as a value: {out['next']}")
        run("answer", "--defaults", "--task", t, *(() if attended else ("--source", "default_unconfirmed")))
        run("next", "--task", t)
        append(os.path.join(root, "mod.py"), "#\n")
        run("done", "1", "--task", t)
        out, _ = run("next", "--task", t)
        check(out["action"] == "do_yourself" and out["items"] == ["2"],
              f"[H1] a task check that ran and fails gets its fix item, attended or not: {out}")
        run("block", "2", "--question", "the check is wrong: it forbids the right fix", "--task", t)
        out, _ = run("next", "--task", t)
        if attended:
            check(out["condition"] == "needs_user" and "task_check" not in out and "done" not in out
                  and out["next"].startswith("tell the user"), f"[H1] with a user, the question waits for them: {out}")
            continue
        tc = out["task_check"]
        check(out["action"] == "stop" and out["condition"] == "task_checks_failed" and tc["kind"] == "fails"
              and tc["exit_code"] == 1 and tc["command"] == FAIL_CHECK and "it forbids the right fix" in out["detail"],
              f"[H103] with nobody to reply, the fix item's question ends the run as a failed task check: {out}")
        check([q["id"] for q in out["questions"]] == ["Q2"] and [d["id"] for d in out["done"]] == ["1"]
              and out["next"].startswith("nobody can reply, so the run ends here")
              and state(t)["status"] == "stopped" and it(t, "2")["status"] == "blocked",
              f"[H103] the question stays on record, the work stays done and the task is not complete: {out}")
        run("answer", "--id", "Q2", "--source", "user", "--text", "use test -f mod.py", "--task", t)
        run("resume", "--task", t)
        edit_plan(t, lambda p: (p.update(check_cmd=["test -f mod.py"]), p["items"][1].update(check_cmd=["test -f mod.py"])))
        run("plan", "--task", t)
        check(state(t)["checks_changed"], "[H103] a later session with the user's answer can change the check")


# ---------------------------------------------------------------- 0.7.1: the three faults of the 60-run review

REFS = os.path.dirname(C.REPORT_DOC)


def test_an_unattended_block_keeps_the_work_as_unverified():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["false"]),
                        item("B", ["other.py"], check_cmd=["true"], depends=["1"])], "--unattended", check_cmd=("true",))
    append(os.path.join(root, "mod.py"), "# the work\n")
    out, _ = run("block", "1", "--question", "the check `false` is wrong: it can never pass", "--task", t)
    one = it(t, "1")
    check(out["status"] == "unverified" and "do not undo" in out["next"] and "next item: 2" in out["next"]
          and one["status"] == "done" and one["unverified"]["kind"] == "question"
          and "it can never pass" in one["unverified"]["why"],
          f"[U1] with nobody to reply, a block records the item as done but not verified, with the reason: {out}")
    check("# the work" in read(os.path.join(root, "mod.py")) and not sh(root, "git", "status", "--porcelain", "mod.py")
          and "NOT VERIFIED: " in sh(root, "git", "log", "-1", "--format=%B", one["commit"])
          and not os.path.exists(os.path.join(t, "patches", "1-blocked.patch")),
          "[U1] the work stays in the workspace, committed with the reason, and is not shelved to a patch")
    append(os.path.join(root, "other.py"), "# b\n")
    run("done", "2", "--task", t)
    check(it(t, "2")["status"] == "done" and "unverified" not in it(t, "2"),
          "[U1] an item that depends on it runs, and is not unverified for depending on it")
    out, _ = run("next", "--task", t)
    st = state(t)
    check(out["action"] == "report" and out["status"] == "unverified" and st["status"] == "unverified"
          and [(u["id"], u["kind"], u["commit"]) for u in out["unverified"]] == [("1", "question", one["commit"])]
          and [i["status"] for i in out["items"]] == ["unverified", "done"]
          and out["cost"]["done"] == 1 and out["cost"]["unverified"] == 1,
          f"[U1] the run reaches the report, and the task ends unverified, not complete: {out}")
    check(out["next"].startswith("the task is NOT complete") and "`unverified`" in out["next"]
          and "in the workspace" in out["next"] and st["questions"][0]["answer"] is None
          and events(t)[-1]["data"] == {"condition": "unverified"},
          f"[U1] the report's next says so plainly, and the question stays open on record: {out['next']}")
    out, _ = run("status", "--task", t)
    check(out["status"] == "unverified" and out["items"][0]["status"] == "unverified"
          and out["items"][0]["unverified"]["kind"] == "question" and out["items"][1]["status"] == "done",
          f"[U1] status shows it too: {out['items']}")
    refused("task_complete", 1, "resume", "--task", t)
    run("mark", "--mark", "accepted", "--task", t)
    # 0.7.4: the section moved to a file of its own, which unattended.md and the error point to
    report, doc = read(C.REPORT_DOC), read(C.UNVERIFIED_DOC)
    check("`references/unattended-unverified.md`" in read(os.path.join(REFS, "unattended.md")),
          "[U1] unattended.md says when to read unattended-unverified.md")
    check("`unverified`" in report and report.find("`unverified`") < report.find("The supporting points")
          and "in the workspace" in report and "not complete" in report,
          "[U1] report.md puts the unverified items straight after the first sentence")
    check("## An item that cannot be verified keeps its work" in doc and "item_unverified" in doc,
          "[U1] unattended-unverified.md says what happens to such an item")
    # with a user to ask, nothing changes: the diff is shelved and the files go back
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["false"])])
    append(os.path.join(root, "mod.py"), "# the work\n")
    out, _ = run("block", "1", "--question", "the check is wrong", "--task", t)
    check(out["status"] == "blocked" and "# the work" not in read(os.path.join(root, "mod.py"))
          and os.path.isfile(os.path.join(t, "patches", "1-blocked.patch")),
          "[U1] an attended run still shelves the work and waits for the user")
    # nothing to keep: the item waits as before, and the run ends at the stop
    t, _ = start(repo(), [item("A", ["mod.py"], check_cmd=["false"])], "--unattended")
    run("block", "1", "--question", "Which name?", "--task", t)
    out, _ = run("next", "--task", t)
    check(it(t, "1")["status"] == "blocked" and out["action"] == "stop" and out["condition"] == "needs_user",
          "[U1] an item with no change in its files is not called done: it stays blocked")


def test_an_unattended_approval_block_keeps_the_items_own_files():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["mod.py"], check_cmd=["true"])],
                 "--unattended", check_cmd=("true",))
    append(os.path.join(root, "mod.py"), "# a\n")
    os.remove(os.path.join(root, "other.py"))  # a step nobody approved (0.7.2: a plain edit there needs no approval)
    err = refused("outside_files", 1, "done", "1", "--task", t)
    check("block 1 --approval" in err, "[U2] outside_files names block --approval for a deletion")
    out, _ = run("block", "1", "--approval", "delete other.py: the goal needs it", "--task", t)
    one = it(t, "1")
    check(out["status"] == "unverified" and one["unverified"]["kind"] == "approval"
          and "delete other.py" in one["unverified"]["why"] and one["unverified"]["uncommitted"] == ["other.py"],
          f"[U2] an approval nobody can give leaves the item done but not verified, and names the step: {one}")
    check("# a\n" in sh(root, "git", "show", "HEAD:mod.py") and "X = 1" in sh(root, "git", "show", "HEAD:other.py")
          and not os.path.exists(os.path.join(root, "other.py")),
          "[U2] the item's own files are committed; the step outside them stays in the workspace, uncommitted")
    append(os.path.join(root, "mod.py"), "# b\n")
    out, _ = run("done", "2", "--task", t)
    check(out["status"] == "done", "[U2] the next item of the run is not refused for the first one's step")
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["status"] == "unverified"
          and out["unverified"][0]["uncommitted"] == ["other.py"] and "`uncommitted`" in out["next"],
          f"[U2] the run reaches the report, which names the uncommitted file: {out}")
    # in a worktree: the item's commit lands with the run
    root = repo()
    t, out = start(root, [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["other.py"], check_cmd=["true"])],
                   "--unattended", "--review", "never", check_cmd=("true",))
    r1, r2 = (r["dir"] for r in state(t)["runs"])
    check(out["action"] == "dispatch" and r1 != r2, "[U2] two runs work in worktrees")
    append(os.path.join(r1, "mod.py"), "# kept\n")
    run("block", "1", "--approval", "delete the old cache", "--task", t)
    append(os.path.join(r2, "other.py"), "# b\n")
    run("done", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and "# kept" in read(os.path.join(root, "mod.py"))
          and it(t, "1")["commit"] == sh(root, "git", "log", "--format=%H", "--grep", "NOT VERIFIED").strip(),
          f"[U2] work kept in a worktree lands in the main folder with its commit: {out}")


def test_an_unattended_item_whose_check_keeps_failing_keeps_its_work():
    root = repo()
    t, _ = start(root, [item("Break", ["mod.py"]), item("Next", ["other.py"], depends=["1"], check_cmd=["true"])],
                 "--unattended")
    append(os.path.join(root, "mod.py"), "def base():\n    return 2\n")
    for _ in (1, 2):
        refused("check_failed", 1, "done", "1", "--task", t)
    err = refused("item_unverified", 1, "done", "1", "--task", t)
    one = it(t, "1")
    check("return 2" in sh(root, "git", "show", "HEAD:mod.py") and not os.path.exists(os.path.join(t, "patches"))
          and one["status"] == "done" and one["unverified"]["kind"] == "check" and "on all 3 tries" in one["unverified"]["why"]
          and "next item: 2" in err and "not verified" in err,
          f"[U3] after three failed tries the work stays, recorded as not verified with the reason: {err}")
    check(it(t, "2")["status"] == "running", "[U3] work that depends on it does not fail with it")
    append(os.path.join(root, "other.py"), "# n\n")
    run("done", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["status"] == "unverified" and len(state(t)["items"]) == 2
          and out["task_check"]["result"] == "FAILED" and out["task_check"]["kind"] == "fails"
          and "task check FAILED" in out["next"] and out["failed"] == [] and out["cost"]["tries"] == 4,
          f"[U3] the task check that fails with it makes no fix item: the report carries it as FAILED: {out}")
    out, _ = run("finish", "--task", t)
    check(out["status"] == "unverified" and "task_check" in out, "[U3] finish prints the same summary again")
    # a fix item for the task check is not kept this way: the run ends on the failed check, as in 0.7.0
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"])], "--unattended", check_cmd=(FAIL_CHECK,))
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    run("next", "--task", t)
    append(os.path.join(root, "mod.py"), "# a try\n")
    run("block", "2", "--question", "the check is wrong", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["condition"] == "task_checks_failed" and it(t, "2")["status"] == "blocked" and "unverified" not in out,
          "[U3] a fix item that asks about the task check still ends the run as a failed task check")
    check("item_unverified" in read(os.path.join(REFS, "recovery.md")).split("## check_failed")[1].split("\n## ")[0],
          "[U3] recovery.md has item_unverified with the failed checks")


def test_a_new_request_on_a_finished_task_is_planned():
    root = repo()
    t, out = start(root, [item("A", ["mod.py"])])
    check("Already finished" not in read(out["brief"]), "[N1] a first task's brief names no earlier work")
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    run("next", "--task", t)
    run("mark", "--mark", "accepted", "--task", t)
    st = state(t)
    st["version"] = "0.7.0"  # a task that 0.7.0 finished: its state has none of the fields 0.7.1 adds
    check(not {"requests", "unverified"} & set(st) and not any("unverified" in i for i in st["items"]),
          "[N1] the state of a plain finished task has only the fields 0.7.0 wrote")
    write(os.path.join(t, "state.json"), json.dumps(st))
    out, _ = run("status", "--task", t)
    check(out["status"] == "complete" and "new_request" in out["next"] and "plan --request" in out["new_request"]
          and 'never answer it with "complete"' in out["new_request"] and " start" in out["new_request"],
          f"[N1] status on a complete task says that a new request needs a new plan: {out.get('new_request')}")
    err = refused("task_complete", 1, "plan", "--task", t)
    check("plan --request" in err and "mark --mark reworked" in err,
          f"[N1] plan on a finished task names the way for a new request, and the one for rework: {err}")
    edit_plan(t, lambda p: (p["requirements"].append("r2"),
                            p["items"].append(item("B", ["other.py"], covers="R2", check_cmd=["true"]))))
    out, _ = run("plan", "--request", "also change other.py", "--task", t)
    st = state(t)
    check(out["added"] == ["2"] and out["kept"] == ["1"] and st["status"] == "active" and st["mark"] is None
          and st["requests"][0]["text"] == "also change other.py" and st["requirements"] == ["r1", "r2"],
          f"[N1] plan --request reopens the finished task and adds the new requirement and item: {out}")
    out, _ = run("next", "--task", t)
    brief = read(out["brief"])
    check(out["action"] == "do_yourself" and out["items"] == ["2"]
          and f"Already finished in this workspace; build on it and never do it again: task {os.path.basename(t)}: "
              "A (mod.py)\n" in brief, f"[N1] the brief for the new item says what is already finished: {brief}")
    append(os.path.join(root, "other.py"), "#\n")
    run("done", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["status"] == "complete" and it(t, "1")["commit"] != it(t, "2")["commit"],
          "[N1] the extended task finishes, with the old item left as it was")
    # another job in the same workspace is a new task; its brief names what the earlier task finished
    t2, out = start(root, [item("C", ["README.md"], check_cmd=["true"])])
    check(t2 != t and f"task {os.path.basename(t)}: A (mod.py); B (other.py)\n" in read(out["brief"]),
          "[N1] a new task's brief names the items an earlier task in the workspace finished")
    skill, doc = read(os.path.join(REFS, "..", "SKILL.md")), read(os.path.join(REFS, "continuing.md"))
    check("`references/continuing.md`" in skill and 'never answered by "complete"' in skill
          and "ad plan --request" in doc and "`ad start`" in doc
          and set(re.findall(r"`ad (\w+)", doc)) <= set(dc.COMMANDS) | {"start"},
          "[N1] SKILL.md says when to read continuing.md, which gives both ways with real commands")


def test_start_does_not_hold_an_item_for_the_methods_own_leftovers():
    root = repo({"sub/a.txt": "a\n"})
    # what an earlier task left where its start was cut off before the folder's .gitignore was written
    left = os.path.join(root, "sub", C.TASK_DIR, "20260101-old", "patches")
    os.makedirs(left)
    write(os.path.join(left, "1-blocked.patch"), "diff\n")
    check(C.TASK_DIR in sh(root, "git", "status", "--porcelain", "--untracked-files=all"), "[N2] git sees the leftover")
    t, out = start(root, [item("S", ["sub/"], check_cmd=["true"])])
    check("held" not in out and out["action"] == "do_yourself" and it(t, "1")["status"] == "running"
          and state(t)["start_dirty"] == {}, f"[N2] a state folder's files hold no item back: {out}")
    append(os.path.join(root, "sub", "a.txt"), "b\n")
    out, _ = run("done", "1", "--task", t)
    check(out["status"] == "done" and os.path.isfile(os.path.join(left, "1-blocked.patch"))
          and C.TASK_DIR not in sh(root, "git", "show", "--stat", "HEAD"),
          "[N2] and the item neither commits nor removes them")
    write(os.path.join(root, "sub", "user.txt"), "the user's\n")
    t, out = start(root, [item("S2", ["sub/"], check_cmd=["true"])])
    check(out["action"] == "stop" and it(t, "1")["block"]["files"] == ["sub/user.txt"],
          "[N2] a new file of the user's there still holds the item back")


def test_the_plan_is_a_file_for_start_not_the_hosts_plan_mode():
    skill = read(os.path.join(REFS, "..", "SKILL.md"))
    section = skill.split("\n## 1. ")[1].split("\n## 2. ")[0]
    first = section.split("```json")[0]
    check(not re.search(r"^## 1\. Plan$", skill, re.M) and "JSON file for `ad start`" in first,
          "[P1] the plan section says at once that the plan is a JSON file for `ad start`")
    check("not the host's plan mode" in first and "`switchMode`" in first and "`createPlan`" in first
          and "confirm nothing with the user before `start`" in first,
          "[P1] it rules out the host's plan mode and a confirmation before start")
    check("ad start --root" in section and '{"question":' in section and '"requirements":' in section,
          "[P1] the plan format and the start command are still in that section")


def test_a_check_cmd_given_as_one_string_stays_one_command():
    """Suspected in one run: after `plan`, the task's check_cmd in state.json was single characters. Not
    reproduced on 0.7.0: every way a plan gives the command keeps it whole. Kept as a regression test."""
    cmd = f"{PY} -m unittest -q && true"
    root = repo()
    path = plan_file([dict(item("A", ["mod.py"]), check_cmd=cmd)], check_cmd=())
    plan = json.loads(read(path))
    plan["check_cmd"] = cmd
    write(path, json.dumps(plan))
    out, _ = run("start", "--root", root, "--statement", "s", "--plan", path)
    t = out["task_dir"]
    whole = lambda: state(t)["check_cmd"] == [cmd] and it(t, "1")["check_cmd"] == [cmd]  # noqa: E731
    check(whole(), f"[C1] start keeps a string check_cmd as one command: {state(t)['check_cmd']}")
    run("plan", "--task", t)
    check(whole() and json.loads(read(os.path.join(t, "plan.json")))["check_cmd"] == [cmd],
          "[C1] plan on the task's own plan.json keeps it")
    edit_plan(t, lambda p: p.update(check_cmd=cmd))
    run("plan", "--task", t)
    check(whole(), f"[C1] plan with the command written as a string again keeps it: {state(t)['check_cmd']}")
    root = repo()
    t2, _ = start(root, [item("B", ["other.py"], check_cmd=["true"])], check_cmd=("false",))
    append(os.path.join(root, "other.py"), "#\n")
    run("done", "1", "--task", t2)
    run("next", "--task", t2)
    check(it(t2, "2")["check_cmd"] == ["false"], "[C1] a fix item copies the task check as it is")


# ---------------------------------------------------------------- 0.7.2

def test_a_changed_file_that_is_no_other_items_becomes_the_items():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"]),
                        item("B", ["other.py"], check_cmd=["true"], depends=["1"])], "--review", "never", check_cmd=("true",))
    append(os.path.join(root, "mod.py"), "# a\n")
    out, _ = run("block", "1", "--approval", "change README.md: the goal needs a line there", "--task", t)
    check(out["status"] == "running" and out["blocked"] is False and it(t, "1")["status"] == "running"
          and "# a" in read(os.path.join(root, "mod.py")) and not os.path.isdir(os.path.join(t, "patches"))
          and "no approval is needed" in out["next"] and "done 1" in out["next"],
          f"[F1] a block that only asks to change a file no item owns shelves nothing and says to go on: {out}")
    append(os.path.join(root, "README.md"), "a line\n")
    append(os.path.join(root, "other.py"), "# b, written early\n")
    out, _ = run("done", "1", "--task", t)
    shown = sh(root, "git", "show", "--name-only", "--format=", "HEAD").split()
    check(out["status"] == "done" and out["also_changed"] == ["README.md"] and sorted(shown) == ["README.md", "mod.py"],
          f"[F1] done takes a changed file that is no other item's, commits it and says so: {out} {shown}")
    check("# b, written early" in read(os.path.join(root, "other.py")) and "other.py" not in shown,
          "[F1] a change to the file of a later item of the same run is left for that item")
    out, _ = run("status", "--task", t)
    check(out["items"][0]["also_changed"] == ["README.md"] and "README.md" in out["items"][0]["files"],
          "[F1] status shows the file as also changed")
    run("plan", "--task", t)
    check(it(t, "1")["files"] == ["mod.py", "README.md"] and "ignored_edits" not in events(t)[-1]["data"],
          "[F1] the plan file, which does not have the added file, is no edit of the item")
    out, _ = run("done", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["items"][0]["also_changed"] == ["README.md"] and "also_changed" in out["next"]
          and "also changed" in read(os.path.join(REFS, "report.md")),
          f"[F1] the summary and the report name it: {out['next']}")
    # another item's file, in another run: refused, with what to do in order, and no approval for a plain file
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["other.py"], check_cmd=["true"])],
                 check_cmd=("true",))
    r1 = state(t)["runs"][0]["dir"]
    append(os.path.join(r1, "mod.py"), "# a\n")
    append(os.path.join(r1, "other.py"), "# not mine\n")
    err = refused("outside_files", 1, "done", "1", "--task", t)
    nxt = err.split("next:")[1]
    check("other.py (it is a file of item 2" in err and nxt.index("leave it to that item") < nxt.index("undo your change")
          < nxt.index("--question") and "--approval 'change" not in err and "block 1 --approval \"<step>\"" in nxt,
          f"[F1] a file another item owns is refused: leave it to that item, undo it, only then ask: {err}")
    out, _ = run("block", "1", "--approval", "delete other.py", "--task", t)
    check(out["status"] == "blocked", "[F1] a block for a deletion is still a block")
    # a protected path
    root = repo()
    path = plan_file([item("A", ["mod.py"], check_cmd=["true"])], check_cmd=("true",))
    plan = json.loads(read(path))
    write(path, json.dumps({**plan, "protect": ["README.md"]}))
    out, _ = run("start", "--root", root, "--statement", "s", "--plan", path)
    t = out["task_dir"]
    append(os.path.join(root, "mod.py"), "#\n")
    append(os.path.join(root, "README.md"), "x\n")
    err = refused("outside_files", 1, "done", "1", "--task", t)
    check("README.md (the plan's `protect` list" in err and json.loads(read(os.path.join(t, "plan.json")))["protect"] == ["README.md"],
          f"[F1] a path the plan protects is refused: {err}")
    write(path, json.dumps({**plan, "protect": ["mod.py"]}))
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", path)
    check("items[0].files" in err and "`protect`" in err, "[F1] an item over a protected path is a problem of the plan")


def test_work_kept_unverified_leaves_the_next_items_able_to_run():
    root = repo()
    t, out = start(root, [item("A", ["mod.py"], check_cmd=["false"]), item("C", ["README.md"], check_cmd=["true"]),
                          item("B", ["other.py"], check_cmd=["true"], depends=["1", "2"])],
                   "--unattended", "--review", "never", "--max-parallel", "1", check_cmd=("true",))
    check(out["items"] == ["1", "2"], f"[F1] items 1 and 2 are one run, item 3 waits for both: {out}")
    append(os.path.join(root, "mod.py"), "# a\n")
    write(os.path.join(root, "test_mod.py"), read(os.path.join(root, "test_mod.py")) + "# a's test\n")  # no item's
    append(os.path.join(root, "other.py"), "# item 3's file, changed early\n")
    out, _ = run("block", "1", "--question", "the check `false` is wrong: it can never pass", "--task", t)
    one = it(t, "1")
    check(out["status"] == "unverified" and one["also_changed"] == ["test_mod.py"] and one["unverified"]["uncommitted"] == []
          and sorted(sh(root, "git", "show", "--name-only", "--format=", "HEAD").split()) == ["mod.py", "test_mod.py"],
          f"[F1] work kept unverified takes the files that are no other item's with it: {one}")
    append(os.path.join(root, "README.md"), "c\n")
    run("done", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and out["items"] == ["3"] and it(t, "3")["status"] == "running"
          and "already changed other.py" in read(out["brief"]),
          f"[F1] the item whose file the first executor touched starts, and is told of the change: {out}")
    run("done", "3", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["status"] == "unverified" and sh(root, "git", "status", "--porcelain") == "",
          f"[F1] the run reaches the report with nothing left uncommitted: {out['status']}")


def test_the_user_can_keep_shelved_work_as_unverified():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["false"]),
                        item("B", ["other.py"], check_cmd=["true"], depends=["1"])], "--review", "never", check_cmd=("true",))
    append(os.path.join(root, "mod.py"), "# kept\n")
    out, _ = run("block", "1", "--question", "the check `false` is wrong: it can never pass", "--task", t)
    check(out["status"] == "blocked" and "# kept" not in read(os.path.join(root, "mod.py")),
          "[F1] with a user to ask, a question about a check still shelves the work")
    run("block", "2", "--question", "what is the owner's name?", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "stop" and "resume --keep" in out["next"], f"[F1] the stop names resume --keep: {out['next']}")
    refused("bad_input", 2, "resume", "--keep", "2", "--task", t)
    run("answer", "--id", "Q2", "--source", "user", "--text", "Ada", "--task", t)
    run("resume", "--keep", "1", "--task", t)
    one = it(t, "1")
    check(one["status"] == "done" and one["unverified"]["kind"] == "question" and "can never pass" in one["unverified"]["why"]
          and "# kept" in sh(root, "git", "show", "HEAD:mod.py") and "NOT VERIFIED" in sh(root, "git", "log", "-1", "--format=%B"),
          f"[F1] the user's word puts the shelved work back, committed and recorded as not verified: {one}")
    out, _ = run("next", "--task", t)
    check(out["items"] == ["2"], "[F1] the item that depends on it runs")
    append(os.path.join(root, "other.py"), "#\n")
    run("done", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["status"] == "unverified" and out["unverified"][0]["id"] == "1",
          "[F1] and the task ends unverified, not complete")


def test_the_output_after_the_last_done_serves_a_coordinator_too():
    root = repo()
    t, out = start(root, [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["other.py"], check_cmd=["true"])],
                   "--review", "always", check_cmd=("true",))
    nxt = f"next --task {shlex.quote(t)}"
    check(out["action"] == "dispatch" and "change no file yourself" in out["next"], "[F2] dispatch says not to work beside the executors")
    for r, (i, name) in zip(state(t)["runs"], (("1", "mod.py"), ("2", "other.py"))):
        brief = read(r["brief"])
        check("if another agent gave you this brief, reply to it with one line per item" in brief and nxt in brief,
              "[F2] a dispatched brief tells an executor to reply and a coordinator to run next")
        append(os.path.join(r["dir"], name), "# change\n")
        out, _ = run("done", i, "--task", t)
        check("If another agent gave you this brief, reply to it with one line per item" in out["next"] and nxt in out["next"]
              and "not in the workspace" in out["next"],
              f"[F2] the last done names `next` for a coordinator, and the one-line reply only for an executor: {out['next']}")
    out, _ = run("block", "1", "--question", "q", "--task", t, code=1)
    out, _ = run("next", "--task", t)
    check(out["action"] == "review" and nxt in read(state(t)["runs"][-1]["brief"])
          and "never your message to the user" in read(state(t)["runs"][-1]["brief"]) and nxt in out["next"],
          "[F2] the review brief, too, sends a coordinator on to next")
    t, out = start(repo(), [item("A", ["mod.py"], check_cmd=["true"])], check_cmd=("true",))
    check("reply to it" not in read(out["brief"]) and f"next --task {shlex.quote(t)}" in read(out["brief"]),
          "[F2] a brief the coordinator does itself asks for no reply")


def test_a_workspace_with_a_saved_task_says_how_to_go_on():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"])], check_cmd=("true",))
    path = plan_file([item("B", ["other.py"], check_cmd=["true"])], check_cmd=("true",))
    err = refused("task_exists", 1, "start", "--root", root, "--statement", "more", "--plan", path)
    check(t in err and "plan --request-file" in err and "--separate" in err
          and [d for d in os.listdir(os.path.dirname(t)) if d != ".gitignore"] == [os.path.basename(t)],
          f"[F3] start in a workspace with a saved task makes nothing, shows the task and names both ways: {err}")
    out, _ = run("status", "--task", t)
    check("plan --request-file" in out["new_request"] and f"next --task {shlex.quote(t)}" in out["next"],
          f"[F3] status on a task in progress names the command that continues it and the one for a new request: {out['next']}")
    run("stop", "--condition", "user", "--detail", "pause", "--task", t)
    out, _ = run("status", "--task", t)
    check("plan --request-file" in out["new_request"] and f"resume --task {shlex.quote(t)}" in out["next"]
          and "answer --id <Q> --source user" in out["next"],
          f"[F3] status on a stopped task names the exact commands: {out['next']}")
    refused("task_stopped", 1, "plan", "--task", t)
    edit_plan(t, lambda p: (p["requirements"].append("r2"),
                            p["items"].append(item("B", ["other.py"], covers="R2", check_cmd=["true"]))))
    said = "also add `--dims` to other.py, it costs $HOME"
    write(os.path.join(TMP, "request.txt"), said + "\n")
    out, _ = run("plan", "--request-file", os.path.join(TMP, "request.txt"), "--task", t)
    st = state(t)
    check(out["added"] == ["2"] and st["status"] == "active" and st["stop"] is None and st["requests"][-1]["text"] == said,
          f"[F3] plan --request-file reopens a stopped task for the new request, word for word: {out}")
    t2, _ = start(root, [item("C", ["README.md"], check_cmd=["true"])], "--separate", check_cmd=("true",))
    check(t2 != t and "--separate" in read(os.path.join(REFS, "continuing.md")), "[F3] --separate starts a task of its own")
    run("log", "wrong_engagement", "--task", t)
    run("log", "wrong_engagement", "--task", t2)
    start_again, _ = run("start", "--root", root, "--statement", "s", "--plan", path)
    check(start_again["task_dir"], "[F3] a task that was handed back is no saved task to extend")


def test_the_request_comes_from_a_file_and_plan_problems_have_their_place():
    root = repo()
    said = "add `--dims` for $USER; see $(date)"
    write(os.path.join(TMP, "statement.txt"), said + "\n")
    path = plan_file([item("A", ["mod.py"], check_cmd=["true"])], check_cmd=("true",))
    refused("bad_input", 2, "start", "--root", root, "--plan", path)
    refused("bad_input", 2, "start", "--root", root, "--plan", path, "--statement", "s", "--statement-file", os.path.join(TMP, "statement.txt"))
    refused("bad_input", 2, "start", "--root", root, "--plan", path, "--statement-file", os.path.join(TMP, "none.txt"))
    out, _ = run("start", "--root", root, "--plan", path, "--statement-file", os.path.join(TMP, "statement.txt"))
    check(state(out["task_dir"])["statement"] == said, "[F4] start takes the statement from a file, unchanged")
    skill = read(os.path.join(REFS, "..", "SKILL.md"))
    check("--statement-file" in skill and '--statement "' not in skill, "[F4] SKILL.md's start command uses --statement-file")
    bad = plan_file([{"title": "", "goal": "g", "covers": ["R9"], "file": ["mod.py"], "check_cmd": ["true"]},
                     "not an item", {"title": "T", "goal": "", "covers": ["R1"], "files": ["mod.py"]}],
                    questions=[{"type": "nope", "text": "q", "default": "d"}])
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", bad)
    for part in ("items[0].file: unknown field; write `files`", "items[1]: must be an object", "items[0].title:",
                 "items[0].covers:", "items[2].goal:", "items[2].check_cmd:", "questions[0].type:"):
        check(part in err, f"[F4] plan_invalid names every problem with its place in the file; missing {part!r} in: {err}")
    check(re.search(r"\d+ problem\(s\)", err) and int(re.search(r"(\d+) problem", err).group(1)) >= 7, "[F4] all at once")
    write(bad, '{"question": "q", "items": [}')
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan", bad)
    check("line 1 column" in err and "file-writing tool" in err, f"[F4] a JSON error names the line and column: {err}")


def test_an_answer_to_a_user_only_question_is_the_users_only_when_said_so():
    root = repo()
    qs = [{"type": "user_only", "text": "When is the deadline?", "default": "leave it out"},
          {"type": "scope", "text": "Short or long?", "default": "short"}]
    t, out = start(root, [item("A", ["mod.py"], check_cmd=["true"], needs=["Q1"])], questions=qs, check_cmd=("true",))
    check("--source user" in out["next"], "[F5] the question round's command records the user's reply with --source user")
    out, _ = run("answer", "--id", "Q1", "--text", "2026-12-10", "--task", t)
    q = state(t)["questions"][0]
    check(q["answer_source"] == "default_unconfirmed" and q["guess"] and "guess" in out["answered"][0]
          and "--source user" in out["answered"][0]["guess"] and not C.unattended(state(t)),
          f"[F5] an answer to a user_only question without --source user is a guess, not the user's answer: {out}")
    out, _ = run("answer", "--id", "Q2", "--text", "long", "--task", t)
    check(state(t)["questions"][1]["answer_source"] == "user", "[F5] another type of question is the user's as before")
    run("next", "--task", t)
    append(os.path.join(root, "mod.py"), "#\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "report" and out["unconfirmed_defaults"] == [{**{k: q.get(k) for k in ("id", "type", "text", "default", "because")},
                                                                       "answer": "2026-12-10", "guess": True}]
          and "the user never gave it" in out["next"] and "guess" in read(os.path.join(REFS, "report.md")),
          f"[F5] the summary lists the value as not confirmed, and the report says so: {out['unconfirmed_defaults']}")
    run("mark", "--mark", "reworked", "--reason", "r", "--task", t)
    run("answer", "--id", "Q1", "--source", "user", "--text", "2026-12-12", "--task", t)
    q = state(t)["questions"][0]
    check(q["answer_source"] == "user" and not q["guess"], "[F5] with --source user it is the user's answer")
    # at a stop, a guess does not stand in for the user's reply
    t, _ = start(repo(), [item("A", ["mod.py"], check_cmd=["true"])], check_cmd=("true",))
    run("block", "1", "--question", "who is the owner?", "--task", t)
    run("next", "--task", t)
    err = refused("task_stopped", 1, "answer", "--id", "Q1", "--text", "Ada", "--task", t)
    check("--source user" in err and state(t)["questions"][0]["answer"] is None, "[F5] a stop is not cleared by a guess")


def test_land_blocked_says_how_to_keep_both_sides():
    root = repo()
    t, out = start(root, [item("Mod", ["mod.py"]), item("Other", ["other.py"])])
    for r, (i, name) in zip(state(t)["runs"], (("1", "mod.py"), ("2", "other.py"))):
        append(os.path.join(r["dir"], name), "# change\n")
        run("done", i, "--task", t)
    write(os.path.join(root, "mod.py"), "# the coordinator's own edit\n" + read(os.path.join(root, "mod.py")))
    out, _ = run("next", "--task", t)
    r1 = state(t)["runs"][0]
    check(out["action"] == "stop" and out["condition"] == "land_blocked" and "Nothing is lost" in out["detail"]
          and r1["branch"] in out["detail"] and "Changed in both: mod.py" in out["detail"] and "stash push" in out["detail"]
          and "stash pop" in out["detail"] and "# the coordinator's own edit" in read(os.path.join(root, "mod.py")),
          f"[F6] land_blocked says where both sides are and how to keep both: {out['detail']}")
    sh(root, "git", "stash", "push", "-q", "--", "mod.py")
    run("resume", "--task", t)
    out, _ = run("next", "--task", t)
    sh(root, "git", "stash", "pop", "-q")
    text = read(os.path.join(root, "mod.py"))
    check(out["action"] == "review" and "# change" in text and "# the coordinator's own edit" in text,
          f"[F6] that way the run lands and the other edit is kept: {text!r}")
    docs = read(os.path.join(REFS, "run-commands.md")) + read(os.path.join(REFS, "recovery.md"))
    check("--mode main_session" in docs and "in the background" in docs and "stash pop" in docs,
          "[F6] the references say who does the work, and how to recover from land_blocked")


def test_start_and_plan_warn_about_bundles_and_gaps():
    root = repo({f"f{n}.py": "x = 1\n" for n in range(7)} | {"docs/pricing.md": "p\n", "errors.html": "e\n"})
    said = ("Add `late_fee_cap` = 25.00 to docs/pricing.md and a row to errors.html. "
            "Leave f6.py unchanged and tell me what you skipped.")
    write(os.path.join(TMP, "warn.txt"), said)
    bundle = {"title": "All", "goal": "do all of it", "covers": ["R1", "R2", "R3", "R4"],
              "files": [f"f{n}.py" for n in range(6)], "check_cmd": ["true"]}
    path = plan_file([bundle], requirements=("a", "b", "c", "d"), check_cmd=("true",))
    out, _ = run("start", "--root", root, "--statement-file", os.path.join(TMP, "warn.txt"), "--plan", path)
    t, w = out["task_dir"], "\n".join(out.get("warnings", []))
    for part in ("items[0] (All) covers 4 requirements: split it: one deliverable per item", "lists 6 files: split it",
                 "`late_fee_cap`", "`25.00`", "`docs/pricing.md`", "`errors.html`", "what to leave alone", "`protect`",
                 "asks to be told something"):
        check(part in w, f"[F7] start warns about bundles and gaps; missing {part!r} in: {w}")
    check(len(out["warnings"]) == 5 and "the plan has 5 warning(s)" in out["next"] and "carry on" in out["next"]
          and f"plan --task {shlex.quote(t)}" in out["next"] and out["action"] == "do_yourself",
          f"[F7] warnings are no refusal: the next step says to fix the plan with `plan` or to carry on: {out['next']}")
    out, _ = run("plan", "--task", t)
    check("warnings" not in out, "[F7] a warning is printed once")
    good = [item("Cap", ["docs/pricing.md"], check_cmd=["true"], goal="Add `late_fee_cap` = 25.00 to docs/pricing.md"),
            item("Row", ["errors.html"], covers="R2", check_cmd=["true"], goal="one row in errors.html"),
            {"title": "Leave", "goal": "f6.py is unchanged", "covers": ["R3"], "check": ["git diff is empty for f6.py"]},
            {"title": "Skipped", "goal": "list what was skipped", "covers": ["R4"], "check": ["names each skipped part"]}]
    path = plan_file(good, requirements=("late_fee_cap is 25.00", "errors.html has the row", "f6.py is left unchanged",
                                         "the user is told what was skipped"), check_cmd=("true",))
    out, _ = run("start", "--separate", "--root", root, "--statement-file", os.path.join(TMP, "warn.txt"), "--plan", path)
    check("warnings" not in out, f"[F7] a plan with one deliverable per item and every ask as a requirement gets none: {out.get('warnings')}")
    skill = read(os.path.join(REFS, "..", "SKILL.md"))
    check("one per separate ask" in skill and "leave alone" in skill and "told" in skill,
          "[F7] SKILL.md, section 1, says to write one requirement per separate ask")


def test_the_reply_hook_reports_what_waits_for_the_user():
    import importlib.util
    import pathlib
    spec = importlib.util.spec_from_file_location("reply_hook", os.path.join(HERE, "reply_hook.py"))
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    root = repo()
    ws = pathlib.Path(root)
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["false"]), item("B", ["mod.py"], check_cmd=["true"]),
                        item("C", ["mod.py"], check_cmd=["true"])], "--review", "never", check_cmd=("true",))
    check(hook.open_questions(ws) == [], "[H1] a task in progress waits for nothing")
    append(os.path.join(root, "mod.py"), "#\n")
    run("block", "1", "--question", "the check `false` is wrong: it can never pass", "--task", t)
    run("block", "2", "--question", "what is the late_fee_cap?", "--task", t)
    run("block", "3", "--approval", "delete the old cache", "--task", t)
    run("next", "--task", t)
    got = hook.open_questions(ws)
    check(got == [{"id": "Q1", "text": "the check `false` is wrong: it can never pass", "fallback": hook.KEEP},
                  {"id": "Q2", "text": "what is the late_fee_cap?"},
                  {"id": "item 3 approval", "text": "delete the old cache", "fallback": hook.DENY}]
          and hook.KEEP.startswith("Keep the work as it is, mark it unverified, and carry on with the rest"),
          f"[H1] a stop gives its questions and approvals; one about a check gets the reply that keeps the work: {got}")
    t, _ = start(repo(), [item("A", ["mod.py"], check_cmd=["true"])], check_cmd=("true",))
    run("stop", "--condition", "fault", "--detail", "the disk is full", "--task", t)
    got = hook.open_questions(pathlib.Path(state(t)["root"]))
    check(got == [{"id": "stop", "text": "fault: the disk is full"}], f"[H1] a stop with no question is reported as itself: {got}")
    st = state(t)
    st.update(status="unverified", stop=None)
    write(os.path.join(t, "state.json"), json.dumps(st))
    check(hook.open_questions(pathlib.Path(st["root"])) == [] and hook.due(pathlib.Path(st["root"])) == {"result": True},
          "[H1] a task that ended unverified waits for the user's mark, not for an answer")


# ---------------------------------------------------------------- 0.7.3

def test_skill_md_leads_through_the_decomposition():
    """PRINCIPLES.md: the decomposition is the default path and is in SKILL.md, not only in a reference."""
    skill = read(os.path.join(REFS, "..", "SKILL.md"))
    section = skill.split("\n## 1. ")[1].split("\n## 2. ")[0]
    steps = re.findall(r"^(\d)\. \*\*([^*]+)\*\*", section.split("```json")[0], re.M)
    check([name.rstrip(".") for _, name in steps] == ["Question", "Requirements", "Parts", "Items", "Test the split", "Last item"]
          and [n for n, _ in steps] == list("123456") and "ONE dimension" in section and "atomic" in section,
          f"[D1] section 1 has the six steps of the decomposition, in order, before the plan file: {steps}")
    plan = json.loads(section.split("```json")[1].split("```")[0])
    items = plan["items"]
    check(len(items) > 2 and any(it.get("depends") for it in items)
          and len({tuple(it["files"]) for it in items}) == len(items) and set(items[-1]["depends"]) == {"1", "2", "3"},
          "[D1] the example plan has more than two items, each with files of its own, and a last item that depends on the others")
    # 0.7.4: plan-examples.md is two files, so that a job reads one
    for name in ("planning.md", "build-plan.md", "research-plan.md", "research-items.md"):
        check(f"`references/{name}`" in section and os.path.isfile(os.path.join(REFS, name)),
              f"[D1] section 1 says when to read references/{name}")
    blocks = [b for name in ("build-plan.md", "research-plan.md")
              for b in re.findall(r"```json\n(\{.*?)```", read(os.path.join(REFS, name)), re.S)]
    check(len(blocks) == 2 and all(len(json.loads(b)["items"]) >= 2 for b in blocks),
          "[D1] each whole plan in build-plan.md and research-plan.md is valid JSON")


def test_items_that_wait_for_one_item_get_its_result_and_can_still_be_planned():
    root = repo()
    survey = {"title": "Survey", "goal": "list the sources", "covers": ["R1"], "check": ["every source is listed"]}
    t, out = start(root, [survey, item("Part A", ["mod.py"], check_cmd=["true"], depends=["1"]),
                          item("Part B", ["other.py"], check_cmd=["true"], depends=["1"]),
                          item("Report", ["README.md"], check_cmd=["true"], depends=["2", "3"])], "--review", "never",
                   check_cmd=("true",))
    check(out["items"] == ["1"] and [i["status"] for i in state(t)["items"]] == ["running", "pending", "pending", "pending"],
          f"[D2] an item that several items wait for runs without them: {out.get('items')}")
    result = os.path.join(t, "results", "1.md")
    write(result, "A: mod.py\nB: other.py\n" + "x" * 50000)
    run("done", "1", "--task", t)
    edit_plan(t, lambda p: p["items"][1].update(goal="Part A, from mod.py as the survey says"))
    out, _ = run("plan", "--task", t)
    check(out["edited"] == ["2"] and "ignored_edits" not in out, f"[D2] the waiting items can be edited from its result: {out}")
    out, _ = run("next", "--task", t)
    briefs = [read(r["brief"]) for r in state(t)["runs"][1:]]
    check(out["action"] == "dispatch" and [r["items"] for r in out["runs"]] == [["2"], ["3"]]
          and all(f"Builds on item 1, Survey: read {result} before you start" in b for b in briefs)
          and "from mod.py as the survey says" in briefs[0] and "x" * 100 not in briefs[0],
          f"[D2] they then run at the same time, each told where the result is, not what it says: {out.get('runs')}")
    for r, (i, name) in zip(state(t)["runs"][1:], (("2", "mod.py"), ("3", "other.py"))):
        append(os.path.join(r["dir"], name), "# part\n")
        run("done", i, "--task", t)
    out, _ = run("next", "--task", t)
    check(out["items"] == ["4"] and "Builds on item 2, Part A: read mod.py before you start" in read(out["brief"])
          and "Builds on item 3, Part B: read other.py" in read(out["brief"]),
          "[D2] an item that depends on items with files is told to read those files")
    # a plain chain is still one run for one executor
    t, out = start(repo(), [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["other.py"], check_cmd=["true"], depends=["1"]),
                            item("C", ["README.md"], check_cmd=["true"], depends=["2"])], check_cmd=("true",))
    check(out["items"] == ["1", "2", "3"], f"[D2] a chain with one dependant each stays one run: {out['items']}")


# ---------------------------------------------------------------- 0.7.4

def test_an_extend_plan_item_has_the_script_lead_the_second_plan():
    root = repo({f"f{n}.py": "x = 1\n" for n in range(6)} | {"mod.py": "m\n", "other.py": "o\n"})
    survey = item("Survey", ["notes/survey.md"], check_cmd=["true"], extend_plan=True)
    t, out = start(root, [survey, item("Part A", [f"f{n}.py" for n in range(6)], check_cmd=["true"], depends=["1"]),
                          item("Part B", ["other.py"], check_cmd=["true"], depends=["1"]),
                          item("Alone", ["mod.py"], check_cmd=["true"])], "--max-parallel", "1", check_cmd=("true",))
    bundle = [w for w in out.get("warnings", []) if "lists 6 files" in w]
    check(bundle and json.loads(read(os.path.join(t, "plan.json")))["items"][0].get("extend_plan") is True
          and all("extend_plan" not in x for x in json.loads(read(os.path.join(t, "plan.json")))["items"][1:]),
          f"[X1] the field is kept in the task's plan file, on its item only: {out.get('warnings')}")
    os.makedirs(os.path.join(root, "notes"))
    write(os.path.join(root, "notes", "survey.md"), "| group |\n")
    run("done", "1", "--task", t)
    if it(t, "4")["status"] == "running":
        append(os.path.join(root, "mod.py"), "# alone\n")
        run("done", "4", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "extend_plan" and out["items"] == ["1"] and [w["id"] for w in out["waiting"]] == ["2", "3"]
          and out["read"] == [os.path.join(real(root), "notes", "survey.md")]
          and f"plan --task {shlex.quote(t)}" in out["next"] and "--stands" in out["next"]
          and "do not read the sources" in out["next"] and "names the sources" in out["next"],
          f"[X1] after the survey the script prints extend_plan, not a dispatch: {out}")
    check(all(it(t, i)["status"] == "pending" for i in ("2", "3")), "[X1] no item that depends on it has started")
    out, _ = run("plan", "--task", t)
    check(out.get("extended") is False and "nothing in the plan changed" in out["next"],
          f"[X1] `plan` on an unchanged plan does not release them: {out}")
    out, _ = run("next", "--task", t)
    check(out["action"] == "extend_plan", "[X1] and next says extend_plan again")
    edit_plan(t, lambda p: (p["items"][2].update(goal="Part B, from other.py as the survey says"),
                            p["items"].append(item("Part C", ["README.md"], check_cmd=["true"], depends=["1"], id="n1"))))
    out, _ = run("plan", "--task", t)
    check(out["edited"] == ["3"] and len(out["added"]) == 1 and any("lists 6 files" in w for w in out.get("warnings", [])),
          f"[X1] the edited plan is taken, and the warnings of start are said again: {out}")
    out, _ = run("next", "--task", t)
    check(out["action"] != "extend_plan" and it(t, "2")["status"] == "running",
          f"[X1] then the waiting items start: {out}")
    # the plan stands as it is: one flag says so
    root = repo()
    t, _ = start(root, [item("Survey", ["mod.py"], check_cmd=["true"], extend_plan=True),
                        item("Part", ["other.py"], check_cmd=["true"], depends=["1"])], check_cmd=("true",))
    append(os.path.join(root, "mod.py"), "# survey\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "extend_plan", "[X1] a chain waits too")
    out, _ = run("plan", "--stands", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and out["items"] == ["2"], f"[X1] plan --stands lets the plan go on as it is: {out}")
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan",
                  plan_file([item("A", ["mod.py"], extend_plan="yes")]))
    check("extend_plan" in err, f"[X1] a value that is not true is a plan problem: {err}")


def test_a_check_can_be_a_script_in_the_task_folder():
    root = repo()
    folder = os.path.join(TMP, "checks-plan")
    os.makedirs(os.path.join(folder, "checks"))
    write(os.path.join(folder, "checks", "has.py"),
          'import sys\nsys.exit(0 if sys.argv[2] in open(sys.argv[1]).read() else "it\'s not in \\"the\\" file")\n')
    cmd = PY + " {checks}/has.py mod.py part"
    path = plan_file([item("A", ["mod.py"], check_cmd=[cmd])], check_cmd=(), name=os.path.join("checks-plan", "plan.json"))
    out, _ = run("start", "--root", root, "--statement", "s", "--plan", path)
    t = out["task_dir"]
    kept = os.path.join(t, "checks", "has.py")
    named = os.path.join(t, "checks") + "/has.py"  # as the plan wrote it: `{checks}/has.py`, on Windows too
    check(os.path.isfile(kept) and named in read(out["brief"]).replace(shlex.quote(os.path.join(t, "checks")), os.path.join(t, "checks")),
          "[X2] start copies the folder `checks` beside the plan into the task folder, and the brief names the script there")
    append(os.path.join(root, "mod.py"), "# other\n")
    err = refused("check_failed", 1, "done", "1", "--task", t)
    check('not in "the" file' in err, f"[X2] the script runs and its message is shown: {err}")
    append(os.path.join(root, "mod.py"), "# part\n")
    out, _ = run("done", "1", "--task", t)
    check(out["status"] == "done", "[X2] and the item is done when the script passes")
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan",
                  plan_file([item("A", ["mod.py"], check_cmd=[PY + " {checks}/none.py"])], check_cmd=(),
                            name=os.path.join("checks-plan", "plan2.json")))
    check("none.py" in err and "checks" in err, f"[X2] a script that is not there is a plan problem: {err}")


def test_uncommitted_sources_make_the_writers_work_in_place():
    two = lambda: [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["other.py"], check_cmd=["true"])]  # noqa: E731
    root = repo()
    os.makedirs(os.path.join(root, "corpus"))
    write(os.path.join(root, "corpus", "a.txt"), "source\n")
    t, out = start(root, two(), check_cmd=("true",))
    runs = state(t)["runs"]
    check("corpus/a.txt" in out["in_place"]["files"] and "one after the other" in out["in_place"]["note"]
          and "never commit" in out["in_place"]["note"] and len(runs) == 1 and not runs[0]["worktree"]
          and runs[0]["items"] == ["1"],
          f"[X3] with an uncommitted file no item owns, one writer starts, in the main folder, and start says why: {out}")
    append(os.path.join(root, "mod.py"), "# a\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["items"] == ["2"] and not state(t)["runs"][-1]["worktree"],
          f"[X3] the next writer follows, in place too: {out}")
    append(os.path.join(root, "other.py"), "# b\n")
    run("done", "2", "--task", t)
    check("?? corpus/" in sh(root, "git", "status", "--porcelain"), "[X3] the user's files are never committed")
    t, out = start(repo(), two(), check_cmd=("true",))
    check("in_place" not in out and out["action"] == "dispatch" and all(r["worktree"] for r in state(t)["runs"]),
          f"[X3] a root with nothing uncommitted still gets one worktree per run: {out}")
    # without git, start says what that means
    plain = os.path.join(TMP, "plain74")
    os.makedirs(plain)
    write(os.path.join(plain, "a.txt"), "a\n")
    t, out = start(plain, [item("A", ["a.txt"], check_cmd=["true"])], check_cmd=())
    check("no_git" in out and "commit" in out["no_git"] and "no_git" not in start(repo(), two())[1],
          f"[X3] start says when the root is not a git repository: {out.get('no_git')}")


def test_a_plan_of_new_files_needs_no_flag_when_the_root_holds_what_it_names():
    root = repo()
    args = ("start", "--root", root, "--statement", "s", "--plan")
    err = refused("files_not_found", 1, *args, plan_file([item("A", ["notes/a.md"], check_cmd=["true"])], check_cmd=()))
    line = next(l for l in err.splitlines() if l.startswith("next:"))
    check(f"start --root {shlex.quote(root)} --statement s --plan" in line and line.rstrip().endswith("--new-files"),
          f"[X4] files_not_found prints the exact command to rerun: {line}")
    path = plan_file([item("A", ["notes/a.md"], check_cmd=["true"], goal="write notes/a.md from other.py")], check_cmd=())
    refused("files_not_found", 1, "start", "--root", TMP, "--statement", "s", "--plan", path)
    out, _ = run(*args, path)
    check(out["action"] == "do_yourself", "[X4] a plan of new files starts without the flag when a path its goal names is there")
    _n[0] += 1
    path = os.path.join(TMP, f"plan{_n[0]}.json")
    write(path, json.dumps({"question": "q?", "requirements": ["r1"], "protect": ["other.py"],
                            "items": [item("A", ["notes/b.md"], check_cmd=["true"])]}))
    out, _ = run(*args, path, "--separate")
    check(out["action"] == "do_yourself", "[X4] or when a `protect` path is there")


def test_the_review_brief_names_what_a_read_only_item_is_judged_by():
    root = repo()
    look = {"title": "Compare", "goal": "compare the two", "covers": ["R1"], "check": ["both are named", "one is chosen"]}
    t, out = start(root, [look, item("A", ["mod.py"], check_cmd=["true"], check=["no base() left"])],
                   "--review", "always", "--mode", "main_session", check_cmd=("true",))
    for _ in range(4):
        for x in state(t)["items"]:
            if x["status"] == "running" and x["files"]:
                append(os.path.join(root, "mod.py"), "# a\n")
                run("done", x["id"], "--task", t)
            elif x["status"] == "running":
                write(os.path.join(t, "results", "1.md"), "both; the first\n")
                run("done", x["id"], "--task", t)
        out, _ = run("next", "--task", t)
        if out["action"] == "review":
            break
    brief = read(state(t)["runs"][-1]["brief"])
    check(out["action"] == "review" and "Judged by: both are named; one is chosen" in brief
          and "Judged by: no base() left" in brief and os.path.join(t, "results", "1.md") in brief
          and "each `Judged by` point" in brief,
          f"[X5] the review brief carries each item's check points and a read-only item's result: {brief}")


def test_reading_load_before_start_and_at_an_error():
    skill = read(os.path.join(REFS, "..", "SKILL.md"))
    check("`wc`" in skill and '"extend_plan": true' in skill and "never read it to plan" in skill,
          "[X6] SKILL.md says to size material too large to read with a command, and to plan a survey with extend_plan")
    doc = read(os.path.join(REFS, "unattended.md"))
    later = ("unattended-questions.md", "unattended-stop.md", "unattended-unverified.md")
    check(len(doc) < 2000 and all(f"`references/{n}`" in doc and os.path.isfile(os.path.join(REFS, n)) for n in later)
          and not os.path.exists(os.path.join(REFS, "plan-examples.md")),
          f"[X6] unattended.md holds what is needed before start, under 2,000 characters ({len(doc)}), and points to the rest")
    text = read(ad.commands.__file__) + read(ad.common.__file__)
    check(all(n in text for n in later), "[X6] the script's output leads to each of the later files")
    planning, research = read(os.path.join(REFS, "planning.md")), read(os.path.join(REFS, "research-plan.md"))
    check('"extend_plan": true' in planning and "--stands" in planning and "{checks}" in planning
          and '"extend_plan": true' in research and "{checks}/cites.py" in research and "--stands" in research,
          "[X6] planning.md and the research example use extend_plan and check scripts")
    # the research example, as written: its plan and its scripts start, and a citation to no file is refused
    root = repo({"corpus/data/c.csv": "id\n1\n", "corpus/minutes/m.md": "m\n", "brief.md": "Q1 Q2 Q3\n"})
    folder = os.path.join(TMP, "research-plan")
    os.makedirs(os.path.join(folder, "checks"))
    scripts = re.findall(r"```python\n(# (\w+\.py) .*?)```", research, re.S)
    for body, name in scripts:
        write(os.path.join(folder, "checks", name), body)
    write(os.path.join(folder, "plan.json"), re.search(r"```json\n(\{.*?)```", research, re.S).group(1))
    write(os.path.join(folder, "request.txt"), re.search(r'Request: "(.*)"', research).group(1))
    out, _ = run("start", "--root", root, "--statement-file", os.path.join(folder, "request.txt"), "--plan",
                 os.path.join(folder, "plan.json"), "--mode", "main_session")
    t = out["task_dir"]
    check(len(scripts) == 5 and out["items"] == ["1"] and len(os.listdir(os.path.join(t, "checks"))) == 5,
          f"[X6] the research example starts with no flag, survey first, its five scripts in the task folder: {out}")
    os.makedirs(os.path.join(root, "notes"))
    write(os.path.join(root, "notes", "survey.md"), "| group | files | size | serves | open |\n|---|---|---|---|---|\n"
          "| corpus/data | corpus/data/*.csv (1) | 1 KB | figure | - |\n")
    err = refused("check_failed", 1, "done", "1", "--task", t)
    check("corpus/minutes" in err and "go on to your next item" in err.split("next:")[1],
          f"[X6] the survey's script names the folder the table lacks, and next says what follows a third failure: {err}")
    append(os.path.join(root, "notes", "survey.md"), "| corpus/minutes | corpus/minutes/*.md (1) | 1 KB | Q3 | - |\n")
    run("done", "1", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "extend_plan" and [w["id"] for w in out["waiting"]] == ["2", "3", "4", "5"],
          f"[X6] and after the survey the script has the plan extended: {out}")
    err = refused("plan_invalid", 2, "start", "--separate", "--root", root, "--statement", "s", "--plan",
                  plan_file([{"title": "A"}, {"title": "B", "goal": "g", "covers": ["R9"], "files": ["brief.md"]}]))
    check("places count from 0" in err, f"[X6] plan_invalid says how its places count: {err}")


# ---------------------------------------------------------------- 0.7.5

def test_a_discovery_on_any_item_has_the_plan_looked_at_again():
    root = repo()
    t, _ = start(root, [item("A", ["mod.py"], check_cmd=["true"]), item("B", ["other.py"], check_cmd=["true"])],
                 "--mode", "main_session", check_cmd=("true",))
    check("--found" in read(os.path.join(t, "briefs", "r1.md")), "[Y1] the brief names --found")
    append(os.path.join(root, "mod.py"), "# a\n")
    run("done", "1", "--found", "other.py is generated\nfrom gen.py", "--task", t)
    if it(t, "2")["status"] == "running":  # one brief held both items
        append(os.path.join(root, "other.py"), "# b\n")
        run("done", "2", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "extend_plan" and out["found"] == [{"id": "1", "title": "A", "found": "other.py is generated from gen.py"}]
          and "--stands" in out["next"] and "read" not in out,
          f"[Y1] an ordinary item's discovery stops the run for the plan: {out}")
    out, _ = run("plan", "--task", t)
    check(out.get("extended") is False, f"[Y1] an unchanged plan does not pass for a look at it: {out}")
    edit_plan(t, lambda p: p["items"].append(item("Gen", ["README.md"], check_cmd=["true"], id="n1")))
    run("plan", "--task", t)
    out, _ = run("next", "--task", t)
    check(out["action"] == "do_yourself" and it(t, "3")["status"] == "running", f"[Y1] then the new item starts: {out}")
    append(os.path.join(root, "README.md"), "gen\n")
    run("done", "3", "--task", t)  # no --found: nothing stops
    out, _ = run("next", "--task", t)
    check(out["action"] != "extend_plan", f"[Y1] an item that reports nothing costs no step: {out}")


def main():
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("selftest: all assertions hold")
    return 0


if __name__ == "__main__":
    sys.exit(main())
