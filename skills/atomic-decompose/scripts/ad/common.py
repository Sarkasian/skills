"""Constants, the Fail error and small helpers that every module uses."""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import shlex

SCHEMA = 2
VERSION = "0.7.4"
TRIES = 3
MAX_PARALLEL = 4
MAX_PARALLEL_LIMIT = 64
ENV_MAX_PARALLEL = "AD_MAX_PARALLEL"
PROJECT_CONFIG = ".atomic-decompose.json"
CHECK_TIMEOUT_S = 600
AUTO_FIXES = 2
TAIL_LINES = 30
TAIL_CHARS = 4000  # the most characters of a log an error message quotes
NAMES_SHOWN = 20  # the most file names an error message lists
TASK_DIR = ".atomic-decompose"
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "decompose.py")  # the entry script
REFS = os.path.join(os.path.dirname(os.path.dirname(SCRIPT)), "references")
REPORT_DOC = os.path.join(REFS, "report.md")
LOG_EVENTS = ("compaction", "asked_again", "wrong_engagement", "tokens")
QUESTION_TYPES = ("scope", "user_only", "confirm", "approval")
SOURCES = ("user", "default_accepted", "default_unconfirmed")
# added to every `needs_user` step: a run with nobody to reply must not take the user's part
UNATTENDED = ("with nobody to reply (an unattended run), do not do it or decide it for the user: end your turn "
              f"and report what is needed ({os.path.join(REFS, 'unattended-stop.md')} says what that report holds)")
# said where an item's work is kept without a check that passed
UNVERIFIED_DOC = os.path.join(REFS, "unattended-unverified.md")


# said where an answer is recorded: the record must hold what the user said, not what the agent made of it
USER_WORDS = ("Record the user's own words and add nothing of yours. A reply that decides nothing (\"no "
              "preference\", \"use your judgement\") is recorded as it is; you then act on the question's default, "
              "but never on one that changes code to make a check pass or changes the check: that check stays "
              "failing and the report says so.")


# said where a check fails: a check is evidence about the work, and a wrong one is the user's to settle
WRONG_CHECK = ("Do not make a check pass that is itself wrong: one that contradicts the item's goal or the request, "
               "expects a wrong value, or can pass only if you special-case a value, break code that is right, "
               "weaken another test or change a file the request says to leave alone. That is a question for the "
               "user, not work to do.")


# a task that has ended: `complete`, or `unverified` when an item's work is kept without a check that passed
ENDED = ("complete", "unverified")


def unverified_items(st):
    """The items whose work is kept (committed, in a git repository) though no check verified it: in a run
    with nobody to reply, an item that asked the user, or whose check still failed on the last try."""
    return [it for it in st["items"] if it["status"] == "done" and it.get("unverified")]


def unattended(st):
    """Nobody can reply in this run: `start --unattended` said so, or a default was recorded as not confirmed.
    A single answer that was recorded as a guess (`answer` without `--source user`) says nothing about that."""
    return bool(st.get("unattended")) or any(q["answer_source"] == "default_unconfirmed" and not q.get("guess")
                                             for q in st["questions"])


def read_words(text, path, flag):
    """The user's words for `--<flag>`, given on the command line or, safe from the shell, in a file."""
    if (text is None) == (path is None):
        raise Fail("bad_input", f"give exactly one of --{flag} or --{flag}-file", 2, "needs_fix",
                   f"write the user's message into a file with your file-writing tool and pass --{flag}-file <file>")
    if path is None:
        return text
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as f:
            return f.read().strip()
    except OSError as e:
        raise Fail("bad_input", f"cannot read --{flag}-file {path}: {e}", 2)


class Fail(Exception):
    def __init__(self, code, message, exit_code=2, resolves="needs_fix", nxt=""):
        super().__init__(message)
        self.code, self.message, self.exit_code, self.resolves, self.nxt = code, message, exit_code, resolves, nxt


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Fail("bad_input", message, 2, "needs_fix",
                   self.prog.replace("decompose.py", f"python3 {shlex.quote(SCRIPT)}", 1) + " --help")


def _now():
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _ts(text):
    return _dt.datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=_dt.timezone.utc)


def _csv(value):
    return [v.strip() for v in value.split(",") if v.strip()] if value else []


def names(paths, shown=NAMES_SHOWN):
    """The paths as one string, cut to the first `shown` with a count of the rest."""
    paths = list(paths)
    more = len(paths) - shown
    return ", ".join(paths[:shown]) + (f" and {more} more" if more > 0 else "")


def cmd_line(task, *args):
    return " ".join([f"python3 {shlex.quote(SCRIPT)}", *args, "--task", shlex.quote(task.dir)])
