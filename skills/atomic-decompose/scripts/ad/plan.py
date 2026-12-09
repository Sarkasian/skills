"""The plan file: reading it, checking it and applying it to the items."""
from __future__ import annotations

import difflib
import json
import os
import posixpath
import re
import sys

from ad.common import Fail, QUESTION_TYPES, TASK_DIR, UNATTENDED, WRONG_CHECK
from ad.checks import check_syntax
from ad.vcs import covered


def _list(value):
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple, dict)) else [value]  # one value stands for a list of one


def _norm_path(p):
    p = str(p).replace("\\", "/").strip()
    while p.startswith("./"):
        p = p[2:]
    return p


def read_plan_file(path):
    try:
        text = sys.stdin.read() if path == "-" else open(path, encoding="utf-8", errors="surrogateescape").read()
        plan = json.loads(text)
    except OSError as e:
        raise Fail("plan_unreadable", f"cannot read {path}: {e}", 2)
    except ValueError as e:
        raise Fail("plan_invalid", f"{path} is not JSON: {e}", 2, "needs_fix",
                   "fix the JSON at that line and column (a missing comma or quote, a quote inside a string that "
                   "needs a backslash), then rerun the same command; write the file with your file-writing tool, "
                   "not through the shell")
    if not isinstance(plan, dict):
        raise Fail("plan_invalid", "the plan must be one JSON object", 2)
    return plan


def plan_items(plan):
    items = plan.get("items") or []
    if isinstance(items, dict):  # accept {"1": {...}} as well as a list
        items = [dict(v, id=v.get("id", k)) if isinstance(v, dict) else v for k, v in items.items()]
    if not isinstance(items, list):
        raise Fail("plan_invalid", f"`items` must be a list of items, not {items!r:.80}", 2, "needs_fix",
                   "write `items` as a JSON list of objects, then rerun the same command")
    return items


def normalise_item(raw):
    if not isinstance(raw, dict):
        return None
    return {"id": str(raw["id"]) if raw.get("id") is not None else None,
            "title": str(raw.get("title") or "").strip(), "goal": str(raw.get("goal") or "").strip(),
            "covers": [str(c) for c in _list(raw.get("covers"))],
            "files": [_norm_path(f) for f in _list(raw.get("files"))],
            "check_cmd": [str(c) for c in _list(raw.get("check_cmd"))],
            "check": [str(c) for c in _list(raw.get("check"))],
            "needs": [str(q) for q in _list(raw.get("needs"))],
            "depends": [str(d) for d in _list(raw.get("depends"))],
            "skill": raw.get("skill") or None, "extend_plan": raw.get("extend_plan") or False}


ITEM_KEYS = ("id", "title", "goal", "covers", "files", "check_cmd", "check", "needs", "depends", "skill", "status",
             "failure", "extend_plan")
EDITED = ("title", "goal", "covers", "files", "check_cmd", "check", "needs", "depends", "skill", "extend_plan")
# a path in running text: `name.ext`, or words joined by `/`
PATH = r"(?<![\w/.-])((?:[\w.-]+/)+[\w.-]*|[\w-]+\.[A-Za-z][A-Za-z0-9]{1,4})(?![\w/-])"
CHECKS = "{checks}"  # in a `check_cmd`: the folder `checks/` beside the plan file, kept in the task folder


def named_paths(plan):
    """The paths a plan file names outside its items' `files`: in `protect`, and in the goals and checks."""
    items = [x for x in plan_items(plan) if isinstance(x, dict)]
    text = "\n".join(str(v) for x in items for k in ("goal", "check_cmd") for v in _list(x.get(k)))
    return [_norm_path(p) for p in _list(plan.get("protect"))] + re.findall(PATH, text)
QUESTION_KEYS = ("id", "type", "text", "default", "because")
PLAN_KEYS = ("question", "requirements", "questions", "check_cmd", "items", "max_parallel", "check_timeout_s",
             "protect")


def shape_problems(plan):
    """What is wrong with the plan file before it is read as a plan, each with its JSON path: an entry that is
    not an object, and a field name that is a slip of a known one (`file` for `files`), which would be dropped
    unread."""
    probs = []

    def slips(obj, known, path):
        for key in obj:
            near = difflib.get_close_matches(str(key), known, 1, 0.75) if key not in known else []
            if near and near[0] not in obj:
                probs.append(f"{path}{key}: unknown field; write `{near[0]}`")
    slips(plan, PLAN_KEYS, "")
    raw = plan.get("items")
    pairs = list(raw.items()) if isinstance(raw, dict) else list(enumerate(raw)) if isinstance(raw, list) else []
    for k, x in pairs:
        where = f"items[{k}]" if isinstance(raw, list) else f"items.{k}"
        if isinstance(x, dict):
            slips(x, ITEM_KEYS, where + ".")
        else:
            probs.append(f"{where}: must be an object with title, goal, covers, files and check_cmd, not {x!r:.40}")
    qs = plan.get("questions")
    if qs is not None and not isinstance(qs, (list, dict)):
        probs.append(f"questions: must be a list of objects, not {qs!r:.40}")
    for i, q in enumerate(qs if isinstance(qs, list) else []):
        if isinstance(q, dict):
            slips(q, QUESTION_KEYS, f"questions[{i}].")
        else:
            probs.append(f"questions[{i}]: must be an object with type, text and default, not {q!r:.40}")
    return probs


def placed(problem, where):
    """A problem of `plan_problems` with the id it starts with turned into the JSON path in the plan file
    (`item 2.goal: ...` becomes `items[1].goal: ...`). An item or question the file does not hold keeps its id."""
    m = re.match(r"(item|question) ([^.:\s]+)", problem)
    place = where.get(m.group(1) + "s", {}).get(m.group(2)) if m else None
    if place is None:
        return problem
    return (f"{m.group(1)}s[{place}]" if isinstance(place, int) else f"{m.group(1)}s.{place}") + problem[m.end():]


def plan_problems(st):
    """Every problem in the plan at once, so one fix round clears them all. Each starts with where it is: a
    field of the plan, or an item or question by id and field (`item 2.goal`), which `placed` turns into the
    JSON path in the plan file."""
    probs = []

    def at(kind, ident, field=""):
        return f"{kind[:-1]} {ident}" + (f".{field}" if field else "")
    if not st["question"]:
        probs.append("question: `question`: one sentence the result must answer")
    if not st["requirements"]:
        probs.append("requirements: `requirements`: list each part of the request")
    qids = {q["id"] for q in st["questions"]}
    for q in st["questions"]:
        if q["type"] not in QUESTION_TYPES:
            probs.append(f"{at('questions', q['id'], 'type')}: {q['id']}: `type` must be one of {', '.join(QUESTION_TYPES)}")
        if not q["text"] or (not q["default"] and q.get("origin") != "block"):
            probs.append(f"{at('questions', q['id'])}: {q['id']}: needs `text` and a `default`")
    live = [it for it in st["items"] if it["status"] != "dropped"]
    for q in st["questions"]:
        if q["type"] == "approval" and q.get("origin") != "block" and not any(q["id"] in it["needs"] for it in live):
            probs.append(f"{at('questions', q['id'])}: {q['id']}: an `approval` question holds back the items that "
                         "`needs` it; no item does. Put it in the `needs` of each item that does the step")
    if not live:
        probs.append("items: `items`: the plan has no items")
    ids, titles = {it["id"] for it in st["items"]}, {}
    reqs = {f"R{i + 1}" for i in range(len(st["requirements"]))}
    done_by = set()
    for it in live:
        name = f"item {it['id']} ({it['title'] or 'no title'})"

        def bad(field, text):
            probs.append(f"{at('items', it['id'], field)}: {name}: {text}")
        if not it["title"]:
            bad("title", "needs a `title`")
        elif it["title"] in titles:
            bad("title", f"title also used by item {titles[it['title']]}")
        titles.setdefault(it["title"], it["id"])
        if not it["goal"]:
            bad("goal", "needs a `goal`")
        if it.get("extend_plan") not in (None, True, False):
            bad("extend_plan", f"`extend_plan` is true or left out, not {it['extend_plan']!r:.40}")
        if it["files"] and not it["check_cmd"]:
            bad("check_cmd", "an item with `files` needs `check_cmd` (the repository's own test command)")
        if not it["files"] and not (it["check"] or it["check_cmd"]):
            bad("check", "a read-only item needs `check` (points to judge its result by)")
        for f in it["files"]:
            norm = posixpath.normpath(f) if f else ""  # `pkg/..` is the root too, and `pkg/../..` is above it
            if norm == ".":
                bad("files", f"file {f!r} is the whole root; name the files or folders the item changes")
                continue
            # On Windows `/x` is not absolute to Python 3.13, and `C:x` is not absolute to any; neither is in the root
            if not f or f.startswith("/") or os.path.isabs(f) or os.path.splitdrive(f)[0] or norm == ".." \
                    or norm.startswith("../") or "/../" in f or f.split("/")[0] in (TASK_DIR, ".git"):
                bad("files", f"file {f!r} must be a path inside the root, not under .git/ or {TASK_DIR}/")
            elif it["status"] != "done" and any(covered(f, [p]) or covered(p, [f]) for p in st.get("protect") or []):
                bad("files", f"file {f!r} is in the plan's `protect`, which no item may change")
        for c in it["covers"]:
            if c not in reqs:
                bad("covers", f"covers {c}, but requirements are {', '.join(sorted(reqs)) or 'none'}")
        done_by.update(it["covers"])
        for q in it["needs"]:
            if q not in qids:
                bad("needs", f"needs {q}, which is not a question")
        for d in it["depends"]:
            if d not in ids or d == it["id"]:
                bad("depends", f"depends on {d}, which is not another item")
    for r in sorted(reqs - done_by, key=lambda r: int(r[1:])):
        probs.append(f"requirements[{int(r[1:]) - 1}]: {r} ({st['requirements'][int(r[1:]) - 1]}): no item `covers` it")
    if _cycle(st):
        probs.append(f"items: `depends` has a cycle: {' -> '.join(_cycle(st))}")
    # ponytail: sees a split command only by its flag, so ["npm", "test"] passes; upgrade: `command -v` first words.
    for x in [st] + live:
        if any(c.lstrip().startswith("-") for c in x["check_cmd"]):
            probs.append(f"{'check_cmd' if x is st else at('items', x['id'], 'check_cmd')}: `check_cmd`: write each "
                         'command whole in one string ("python3 -m unittest -q"), not as words')
    # a check that cannot be parsed can never pass: found here, before any item runs, not after the work is done
    seen = set()
    for x in [st] + [it for it in live if it["status"] == "pending"]:
        for c in x["check_cmd"]:
            why = None if c in seen else check_syntax(c)
            seen.add(c)
            if why:
                probs.append(f"{'check_cmd' if x is st else at('items', x['id'], 'check_cmd')}: `check_cmd` "
                             f"{c if len(c) < 90 else c[:87] + '...'!r} can never pass: {why}. Write it so "
                             "that it parses; put code longer than a line in a script file that the command runs")
    return probs


def script_problems(st, checks_dir):
    """A check script that is not there fails every try of its item: found before any item runs."""
    probs = []
    for x in [st] + [it for it in st["items"] if it["status"] not in ("dropped", "done")]:
        for name in dict.fromkeys(n for c in x["check_cmd"] for n in re.findall(re.escape(CHECKS) + r"/([\w.-]+)", c)):
            if not os.path.isfile(os.path.join(checks_dir, name)):
                probs.append(f"{'check_cmd' if x is st else 'item ' + x['id'] + '.check_cmd'}: `check_cmd` runs "
                             f"{CHECKS}/{name}, and there is no file {name} in the folder `checks` beside the plan "
                             f"file: write it there ({os.path.join(checks_dir, name)} once the task has started)")
    return probs


LEAVE = re.compile(r"\b(leave|keep|do not|don't|unchanged)\b", re.I)
TELL = re.compile(r"\b(tell me|report|let me know)\b", re.I)
SAYS_LEAVE = re.compile(r"\b(leave|left|keep|kept|not|never|unchanged|untouched|preserve[sd]?|without)\b", re.I)
SAYS_TELL = re.compile(r"\b(tell|told|report(ed|s)?|let .{0,30}know|say|says|list(ed|s)?|state[sd]?|name[sd]?)\b", re.I)
MANY_COVERS, MANY_FILES = 3, 5


def plan_warnings(st, where=None):
    """What in the plan looks like a bundle or a gap, each with what to change. Warnings, not refusals: the
    script cannot know the request, so the coordinator fixes the plan or carries on. Measured against the user's
    words: the statement, and each later request."""
    where, out = where or {}, []
    live = [it for it in st["items"] if it["status"] == "pending" and it.get("origin") == "plan"]
    for it in live:
        place = where.get("items", {}).get(it["id"])
        name = (f"items[{place}]" if isinstance(place, int) else f"item {it['id']}") + f" ({it['title']})"
        if len(it["covers"]) > MANY_COVERS:
            out.append(f"{name} covers {len(it['covers'])} requirements: split it: one deliverable per item, each "
                       "with its own goal, files and check")
        if len(it["files"]) > MANY_FILES:
            out.append(f"{name} lists {len(it['files'])} files: split it: one deliverable per item (items that "
                       "share a file still run in order)")
    said = "\n".join([st.get("statement") or ""] + [r["text"] for r in st.get("requests") or []])
    items = [it for it in st["items"] if it["status"] != "dropped"]
    files = [f for it in items for f in it["files"]]
    hay = "\n".join(st["requirements"] + [it["goal"] for it in items] + files
                    + [f"{q['text']} {q['default']}" for q in st["questions"]]).lower()
    quoted = re.findall(r"`([^`\n]{1,80})`", said)
    # a path: `name.ext`, or words joined by `/` that end in `/`, hold a dot or have two `/` ("and/or" is no path)
    paths = [p for p in re.findall(PATH, said)
             if "/" not in p or p.endswith("/") or "." in p or p.count("/") > 1]
    paths = [p.rstrip(".") for p in paths]
    numbers = re.findall(r"(?<![\w.])\d[\d.,:/-]*\d%?|(?<![\w.])\d%", said)
    missing = [t for t in dict.fromkeys(quoted + paths + numbers)
               if t.lower() not in hay and not (t in paths and covered(t, files))]
    if missing:
        out.append("the request names these, and no requirement, goal or `files` has them: "
                   + ", ".join(f"`{t}`" for t in missing[:12]) + (f" and {len(missing) - 12} more" if len(missing) > 12 else "")
                   + ". Write each value and name into the goal of the item that uses it, word for word, and each "
                   "file into that item's `files` (an executor may change only those)")
    reqs = "\n".join(st["requirements"])

    def words(m):  # the sentence of the request that holds the match
        return " ".join(said[said.rfind(".", 0, m.start()) + 1:m.end() + 60].split())[:120]
    m = LEAVE.search(said)
    if m and not SAYS_LEAVE.search(reqs):
        out.append(f"the request says what to leave alone (\"{words(m)}\") "
                   "and no requirement does: add one requirement for each thing to leave as it is, covered by the "
                   "item whose check proves it; a file or folder that must not change also goes in the plan's "
                   "`protect` list")
    m = TELL.search(said)
    if m and not SAYS_TELL.search(reqs):
        out.append(f"the request asks to be told something (\"{words(m)}\") "
                   "and no requirement does: add one requirement for each thing the user wants reported, covered "
                   "by an item that finds it (a read-only item with `check`, or the item that does the work)")
    return out


def _cycle(st):
    deps = {it["id"]: it["depends"] for it in st["items"] if it["status"] != "dropped"}
    seen, stack = set(), []

    def visit(i):
        if i in stack:
            return stack[stack.index(i):] + [i]
        if i in seen or i not in deps:
            return None
        seen.add(i)
        stack.append(i)
        for d in deps[i]:
            c = visit(d)
            if c:
                return c
        stack.pop()
        return None

    for i in deps:
        c = visit(i)
        if c:
            return c
    return None


def _user_said(st, it=None):
    """The question an executor asked with `block` (of this item, or of any) that the user answered: the only
    thing that lets `plan` change or give up a check after it failed. A default answers no such question."""
    return next((q for q in st["questions"] if q.get("origin") == "block" and q["answer_source"] == "user"
                 and (it is None or q["id"] in it["needs"])), None)


def _check_change(st, task, it, new):
    """A check that ran and failed is evidence, so it is not swapped for one that passes: only after the user
    answered a question about it, and then on the record, for the report."""
    old = (it or st)["check_cmd"]
    q = _user_said(st, it)
    what = f"item {it['id']}'s check" if it else "the task check"
    if q is None:
        raise Fail("check_locked", f"{what} `{'; '.join(old)}` has failed, so `plan` does not change it"
                   + (" or drop the item" if it else "") + ": no question about it has the user's answer", 1,
                   "needs_user", "leave the check as it is. " + WRONG_CHECK + " If the check is wrong, the item's "
                   "executor asks with `block <id> --question`; at the stop, tell the user and wait. " + UNATTENDED)
    change = {"item": it["id"] if it else None, "from": old, "to": new, "question": q["id"], "answer": q["answer"]}
    st.setdefault("checks_changed", []).append(change)
    task.event("check_changed", it["id"] if it else None, change)


def apply_plan(st, plan, task):
    """Merge a plan file into the state: new items are added; items not started are edited, or dropped by
    `"status": "dropped"`. Items the file leaves out are kept as they are."""
    out = {"added": [], "edited": [], "dropped": [], "kept": []}
    shape = shape_problems(plan)
    where = {"items": {}, "questions": {}}  # id -> the place in the file, for the path of a problem
    if "protect" in plan:  # paths that no item may change: `done` refuses a change to one
        st["protect"] = [_norm_path(p) for p in _list(plan["protect"])]
    if "question" in plan:
        st["question"] = str(plan["question"] or "").strip()
    if "requirements" in plan:
        st["requirements"] = [str(r) for r in _list(plan["requirements"])]
    if "check_cmd" in plan:
        new_cmd = [str(c) for c in _list(plan["check_cmd"])]
        if new_cmd != st["check_cmd"] and (st.get("check_failed") or any(
                it.get("check_failed") and it["status"] not in ("done", "dropped") for it in st["items"])):
            _check_change(st, task, None, new_cmd)
        st["check_cmd"] = new_cmd
    by_q = {q["id"]: q for q in st["questions"]}
    for n, raw in enumerate(_list(plan.get("questions"))):
        if not isinstance(raw, dict):
            continue
        q = by_q.get(str(raw.get("id"))) if raw.get("id") else None
        if q is None:
            q = {"id": f"Q{len(st['questions']) + 1}", "asked": False, "answer": None, "answer_source": None,
                 "changed_at": None, "affected": [], "origin": "plan"}
            st["questions"].append(q)
        where["questions"][q["id"]] = n
        if q["answer"] is None:
            q.update(type=str(raw.get("type") or "scope"), text=str(raw.get("text") or ""),
                     default=str(raw.get("default") or ""), because=raw.get("because"))
    # Only the items from before this call: an id the file gives a new item (0, 1, 2 ...) is the file's own name
    # for it, and must not be read as the generated id of another new item added a moment ago.
    by_id = {it["id"]: it for it in st["items"]}
    alias, touched = {}, []
    open_states = ("pending", "failed", "blocked")
    in_file = plan.get("items")
    for n, raw in enumerate(plan_items(plan)):
        new = normalise_item(raw)
        if new is None:
            continue
        old = by_id.get(new["id"]) if new["id"] else None
        place = list(in_file)[n] if isinstance(in_file, dict) else n
        if raw.get("status") == "dropped":
            if old is not None and old["status"] == "dropped":  # the same plan file, applied again
                continue
            if old is None or old["status"] not in open_states:
                raise Fail("plan_invalid", f"item {new['id']} cannot be dropped: " + (
                    "there is no such item" if old is None else f"it is {old['status']}, and only an item that "
                    "is pending, failed or blocked can be"), 2, "needs_fix",
                    "take its `\"status\": \"dropped\"` out of the plan file and rerun; a running item can be "
                    "dropped after its executor has replied and `next` has run")
            if old.get("check_failed"):
                _check_change(st, task, old, None)
            old["status"] = "dropped"
            out["dropped"].append(old["id"])
            continue
        if raw.get("status") == "failed" and old is not None and old["status"] in ("pending", "blocked"):
            # the user said to leave it: the item ends failed, with the reason, and its check stays as it is
            why = " ".join(str(raw.get("failure") or "").split())
            if not why:
                raise Fail("plan_invalid", f"item {old['id']}: `\"status\": \"failed\"` needs `failure`, the "
                           "reason in the user's words", 2, "needs_fix", "add it and rerun")
            from ad.runs import fail_item  # here, not at the top: commands loads this module before runs
            fail_item(task, st, old, why)
            out.setdefault("failed", []).append(old["id"])
            continue
        if old is None:
            given, new["id"] = new["id"], str(max([int(i["id"]) for i in st["items"]] + [0]) + 1)
            if given:
                alias[given] = new["id"]
            new.update(status="pending", tries=0, notes=[], commit=None, result=None, block=None, run=None,
                       failure=None, origin="plan")
            st["items"].append(new)
            where["items"][new["id"]] = place
            touched.append(new)
            out["added"].append(new["id"])
            continue
        where["items"][old["id"]] = place
        also = old.get("also_changed") or []  # files `done` added to the item: the plan file may or may not have them
        if old["status"] in open_states:
            fields = {k: new[k] for k in EDITED}
            # Compare like with like: the item as a plan file gives it. `block --question` adds its question to the
            # item's needs in the state alone, so that need is no edit; a real edit withdraws the question.
            asked, was = (old["block"] or {}).get("question"), normalise_item(old)
            was["needs"], fields["needs"] = ([n for n in ns if n != asked] for ns in (was["needs"], fields["needs"]))
            fields["files"] += [f for f in also if f not in fields["files"]]
            if old.get("check_failed") and was["check_cmd"] != fields["check_cmd"]:
                _check_change(st, task, old, fields["check_cmd"])
            if any(was[k] != v for k, v in fields.items()) or (old["status"] != "pending"
                                                                and raw.get("status") == "pending"):
                old.update(fields, status="pending", block=None, failure=None, tries=0)
                out["edited"].append(old["id"])
        else:
            out["kept"].append(old["id"])
            # An edit to an item that is running or done changes nothing, so say so instead of dropping it unseen.
            # A question the item asked with `block` is in its needs in the state, and may not be in the file.
            asked = {q["id"] for q in st["questions"] if q.get("origin") == "block"}
            was, now = normalise_item(old), dict(new)
            was["needs"], now["needs"] = ([n for n in ns if n not in asked] for ns in (was["needs"], now["needs"]))
            now["files"] = now["files"] + [f for f in also if f not in now["files"]]
            if old["status"] in ("running", "done") and any(
                    was[k] != now[k] for k in EDITED):
                out.setdefault("ignored_edits", []).append(old["id"])
        touched.append(old)
    for it in touched:  # `depends` may name the plan file's own ids for new items
        it["depends"] = [alias.get(d, d) for d in it["depends"]]
    probs = shape + [placed(p, where) for p in plan_problems(st) + script_problems(st, os.path.join(task.dir, "checks"))]
    if probs:
        raise Fail("plan_invalid", f"{len(probs)} problem(s) in the plan, each with its place in the file "
                   "(`items[1]` is the second item: places count from 0):\n- "
                   + "\n- ".join(probs), 2, "needs_fix",
                   "fix every listed problem in the plan file, then rerun the same command")
    warnings = [w for w in plan_warnings(st, where) if w not in st.get("warned", [])]
    if warnings:  # said once: a warning the coordinator judged wrong is not repeated at every `plan`
        st["warned"] = st.get("warned", []) + warnings
        out["warnings"] = warnings
    write_plan_file(task, st)
    return out


def add_question_to_plan_file(task, st, q, item_id):
    """Put a question that `block` asked, and the item's need of it, into plan.json, and change nothing else in
    the file: it may hold edits the coordinator has not applied with `plan` yet. A missing file is written from
    the state. A file that is not a plan (not JSON, perhaps half written at this moment) or that does not have
    the item is left as it is; the state has the question either way."""
    if not os.path.exists(task.plan_path):
        return write_plan_file(task, st)
    try:
        plan = read_plan_file(task.plan_path)
    except Fail:
        return
    raw, known = plan.get("items"), plan.get("questions") or []
    pairs = raw.items() if isinstance(raw, dict) else [(None, x) for x in raw] if isinstance(raw, list) else []
    mine = [x for k, x in pairs if isinstance(x, dict) and str(x.get("id", k)) == item_id]
    if not mine or not isinstance(known, list):
        return
    plan["questions"] = known + [{k: q[k] for k in ("id", "type", "text", "default", "because")}]
    for x in mine:
        x["needs"] = [n for n in _list(x.get("needs")) if n != q["id"]] + [q["id"]]
    with open(task.plan_path, "w", encoding="utf-8", errors="surrogateescape") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)


def write_plan_file(task, st):
    """The task's own plan.json, with ids, is the file to edit for `plan`. Its items carry no status: in a plan
    file `status` is only ever an instruction (`"dropped"` drops an open item, `"pending"` retries a failed or
    blocked one), and a status written here would be read back as one. The `status` command shows the statuses."""
    plan = {"question": st["question"], "requirements": st["requirements"], "check_cmd": st["check_cmd"],
            **({"protect": st["protect"]} if st.get("protect") else {}),
            "questions": [{k: q[k] for k in ("id", "type", "text", "default", "because")} for q in st["questions"]],
            "items": [{**{k: it[k] for k in ("id", "title", "goal", "covers", "files", "check_cmd", "check",
                                             "needs", "depends", "skill")},
                       **({"extend_plan": True} if it.get("extend_plan") else {})}
                      for it in st["items"] if it["status"] != "dropped"]}
    with open(task.plan_path, "w", encoding="utf-8", errors="surrogateescape") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
