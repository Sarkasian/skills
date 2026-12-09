#!/usr/bin/env python3
"""Task state script for the atomic-decompose skill (standard library only, plus git for commits).

Run `python3 decompose.py <command> --help` for each command's flags. Every command except
`start` takes `--task <task-dir>`. JSON on stdout; errors on stderr as

    ERROR [<code>] <message>
    resolves: auto_retry | needs_fix | needs_user
    next: <exact next step>

Exit codes: 0 ok, 1 a check failed or work is refused, 2 bad input, 3 saved-state fault.

The coordinator plans and asks; this script groups the work. Items that share a file, or depend on
each other, form one run: one executor does them in order, calling `done` after each. Runs that share
no file work at once, each in its own git worktree. One run works in place.
max_parallel, the most runs that work at once, is the task's own value: the first setting that
applies at start is --max-parallel, the plan's max_parallel, AD_MAX_PARALLEL, ~/.config/atomic-decompose/
config.json (Windows %APPDATA%), .atomic-decompose.json in the git top, then 4. doctor reports which applies
and from where; tune changes the task value between rounds.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the installed skill folder
# python3 -P, -I and PYTHONSAFEPATH leave the script's folder off sys.path, so put it there
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

from ad.common import (Fail, LOG_EVENTS, MAX_PARALLEL, MAX_PARALLEL_LIMIT, Parser, PROJECT_CONFIG, SOURCES,
                       UNATTENDED)
from ad.state import Task
from ad.commands import (cmd_annotate, cmd_answer, cmd_block, cmd_decide, cmd_doctor, cmd_done, cmd_finish, cmd_log,
                         cmd_mark, cmd_next, cmd_plan, cmd_resume, cmd_start, cmd_status, cmd_stop, cmd_tune,
                         stop_action)


def build_parser():
    p = Parser(prog="decompose.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True, parser_class=Parser)

    def cmd(name, help_text, task=True):
        s = sub.add_parser(name, help=help_text, description=help_text)
        if task:
            s.add_argument("--task", required=True, help="the task folder start printed")
        return s

    s = cmd("start", "Create a task from a plan file; prints the questions to ask, or the first action.", task=False)
    s.add_argument("--plan", required=True, help="plan JSON file, or - for stdin (SKILL.md shows the format)")
    s.add_argument("--statement-file", help="a file that holds the user's request, verbatim: write it with your "
                                            "file-writing tool, so that the shell changes nothing in it")
    s.add_argument("--statement", help="the request on the command line instead; the shell expands a backtick or "
                                       "a `$` in it, so prefer --statement-file")
    s.add_argument("--separate", action="store_true",
                   help="start a task of its own although this root already holds one: only for a job that the "
                        "saved task's requirements and files have nothing to do with")
    s.add_argument("--root", default=".", help="the folder the items change, where their file paths start "
                                               "(default: the current folder)")
    s.add_argument("--new-files", action="store_true", help="every planned file is new, and the root holds nothing else the plan names "
                                                           "either: start then does not take the root for a wrong one")
    s.add_argument("--unattended", action="store_true",
                   help="nobody can reply during this run: a task check that fails then ends the run with the "
                        "check reported as failed, instead of waiting on a question; and an item that asks the "
                        "user, or whose check fails on every try, keeps its work, recorded as done but not verified")
    s.add_argument("--mode", choices=("auto", "delegate", "main_session"), default="auto",
                   help="auto: one run is done in the main session, more go to executors; delegate: always "
                        "executors; main_session: everything in the main session")
    s.add_argument("--max-parallel", type=int, default=None,
                   help="most runs at once; the task value is the first setting that applies: this flag, "
                        "the plan file's max_parallel, AD_MAX_PARALLEL, the user config file, "
                        f"{PROJECT_CONFIG} in the git top, {MAX_PARALLEL}")
    s.add_argument("--review", choices=("auto", "always", "never"), default="auto",
                   help="auto: review the work that executors did, not the coordinator's own")
    s = cmd("plan", "Apply an edited plan file (default: the task's plan.json) to the items not started.")
    s.add_argument("file", nargs="?", help="the plan JSON file to apply (default: the task's plan.json)")
    s.add_argument("--request-file", "--statement-file", dest="request_file",
                   help="a file that holds the user's new request, verbatim, whose requirements and items the plan "
                        "file now adds; reopens a task that has ended or stopped, and the briefs then name the "
                        "finished items as done")
    s.add_argument("--stands", action="store_true",
                   help="after an `extend_plan` item: its result shows that the plan stands as it is, so the items "
                        "that wait on it may start without a change to the plan")
    s.add_argument("--request", help="that request on the command line instead; the shell expands a backtick or a "
                                     "`$` in it, so prefer --request-file")
    s = cmd("answer", "Record an answer; --defaults takes every open question's default.")
    s.add_argument("--id", help="the question id, such as Q1")
    s.add_argument("--text", help="the answer: the user's own words, nothing of yours added")
    s.add_argument("--source", choices=SOURCES, default=None,
                   help="where the answer comes from: `user` when --text is the user's own reply. Without it, an "
                        "answer to a `user_only` question is recorded as default_unconfirmed, a guess of yours "
                        "that the summary lists as not confirmed; other questions default to `user`")
    s.add_argument("--defaults", action="store_true",
                   help="take the default of every open question: the user accepted them; or, with --source "
                        "default_unconfirmed, nobody could be asked (an unattended run), and the summary lists "
                        "each as not confirmed; an `approval` question is then left open")
    s = cmd("annotate", "Add a note to an open item, or list its notes; the item's next brief carries its notes.")
    s.add_argument("--item", required=True, help="the item id")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--note", help="the direction for the item's next executor; kept as one line")
    g.add_argument("--list", action="store_true", help="print the item's notes")
    s.add_argument("--source", choices=("user", "system"), default="user", help="who the note comes from")
    cmd("next", "Land finished runs, run the task checks, and print the next action.")
    s = cmd("done", "Executor: run an item's checks and commit it.")
    s.add_argument("id", help="the item id, as the brief gives it")
    s.add_argument("--result", help="a read-only item's result file (default: the path its brief names)")
    s.add_argument("--no-change", help="why the item needs no file change")
    s.add_argument("--found", help="one sentence: a fact you met that the plan did not know and that changes work "
                                   "still to come; the coordinator plans again before the next item starts")
    s = cmd("block", "Executor: park an item on a question for the user or an approval.")
    s.add_argument("id", help="the item id, as the brief gives it")
    s.add_argument("--question", help="a question only the user can answer")
    s.add_argument("--default", help="the answer you would act on")
    s.add_argument("--approval", help="the step outside the goal")
    s = cmd("decide", "Record a choice, its criteria and each rejected option.")
    s.add_argument("--question", required=True, help="what had to be chosen")
    s.add_argument("--chosen", required=True, help="the option taken")
    s.add_argument("--reject", action="append", default=[], help="\"<option>::<why it lost>\", once per option")
    s.add_argument("--criteria", help="question ids holding the criteria")
    s.add_argument("--because", help="workspace evidence, when no question holds the criteria")
    s.add_argument("--supersedes", help="the id of an earlier decision this one replaces, such as D1")
    cmd("status", "Print the plan, answers, decisions, progress and the next command.")
    s = cmd("resume", "Restart a stopped task after the user replied.")
    s.add_argument("--approve", help="item ids whose step the user approved")
    s.add_argument("--deny", help="item ids whose step the user refused")
    s.add_argument("--keep", help="item ids whose shelved work the user said to keep as it is, without a check that "
                                  "passes: it is put back and committed, and the item is done but not verified")
    s.add_argument("--new-session", action="store_true",
                   help="record that a new session, without the earlier conversation, took the task up")
    s = cmd("stop", "Stop the task.")
    s.add_argument("--condition", choices=("user", "fault"), required=True,
                   help="user: the user asked to stop; fault: something outside the task is broken")
    s.add_argument("--detail", required=True, help="why, in one sentence; resume and status show it")
    cmd("finish", "Check that everything is committed and passes; complete the task and print its summary.")
    s = cmd("mark", "Record the user's mark.")
    s.add_argument("--mark", choices=("accepted", "reworked", "unmarked"), required=True,
                   help="accepted: the user took the result; reworked: the user asked for changes (reopens the "
                        "task); unmarked: the user said neither")
    s.add_argument("--reason", help="what the user said; required with reworked")
    s = cmd("log", "Record a run-record event.")
    s.add_argument("event", choices=LOG_EVENTS, help="the event to record; wrong_engagement hands the task back")
    s.add_argument("--ref", help="the item, question or run id the event is about")
    s.add_argument("--data", help="a JSON object with the event's details")
    s = cmd("tune", "Change the task's max_parallel for the next round.")
    s.add_argument("--max-parallel", type=int, required=True,
                   help=f"an integer from 1 to {MAX_PARALLEL_LIMIT}")
    d = cmd("doctor", "Show which max_parallel applies to a folder and from which layer.", task=False)
    d.add_argument("--root", default=".", help="workspace to check (default: the current folder)")
    d.add_argument("--max-parallel", type=int, default=None,
                   help="what a start --max-parallel here would set")
    return p


COMMANDS = {"next": cmd_next, "plan": cmd_plan, "answer": cmd_answer, "done": cmd_done, "block": cmd_block,
            "decide": cmd_decide, "status": cmd_status, "resume": cmd_resume, "stop": cmd_stop,
            "finish": cmd_finish, "mark": cmd_mark, "log": cmd_log, "tune": cmd_tune, "annotate": cmd_annotate}
ANY_STATUS = {"status", "answer", "resume", "stop", "log", "mark", "finish", "next", "done", "block", "annotate"}


def run(argv):
    a = build_parser().parse_args(argv)
    a.argv = list(argv)  # for an error that names the same command again
    if a.command == "start":
        return cmd_start(a)
    if a.command == "doctor":
        return cmd_doctor(a)
    task = Task(a.task)
    if not os.path.isfile(task.state_path):
        raise Fail("bad_input", f"no task at {task.dir} (no state.json)", 2)
    # a new request from the user reopens a stopped task: `plan --request`
    if a.command not in ANY_STATUS and task.load()["status"] == "stopped" \
            and not (a.command == "plan" and (a.request or a.request_file)):
        raise Fail("task_stopped", "the task is stopped", 1, "needs_user", stop_action(task, task.load())["next"])
    if a.command not in ("status", "next", "resume", "log") and task.load()["status"] == "handed_back":
        raise Fail("handed_back", "the task was handed back, so this method no longer runs on it", 1, "needs_fix",
                   "carry on as normal work, without this method")
    return COMMANDS[a.command](task, a)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if hasattr(sys.stdout, "reconfigure"):  # a file name that is not UTF-8 is printed as its bytes, not a crash
        sys.stdout.reconfigure(errors="surrogateescape")  # (stderr already escapes what it cannot encode)
    try:
        out = run(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0
    except Fail as e:
        nxt = e.nxt or "see --help"
        if e.resolves == "needs_user" and "nobody to reply" not in nxt:  # the step is the user's, never the agent's
            nxt += "; " + UNATTENDED
        print(f"ERROR [{e.code}] {e.message}\nresolves: {e.resolves}\nnext: {nxt}", file=sys.stderr)
        return e.exit_code
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
