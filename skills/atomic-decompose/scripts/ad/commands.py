"""One function per command."""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shlex
import shutil

from ad.common import (AUTO_FIXES, CHECK_TIMEOUT_S, cmd_line, _csv, ENDED, ENV_MAX_PARALLEL, Fail, MAX_PARALLEL,
                       MAX_PARALLEL_LIMIT, names, _now, PROJECT_CONFIG, read_words, REFS, REPORT_DOC, SCHEMA, SCRIPT, TASK_DIR, TRIES, _ts,
                       UNATTENDED, unattended, unverified_items, UNVERIFIED_DOC, USER_WORDS, VERSION, WRONG_CHECK)
from ad.state import locked, _quiet, resolve_max_parallel, Task, usable_max_parallel, user_config_path
from ad.plan import (add_question_to_plan_file, apply_plan, _list, named_paths, _norm_path, plan_items,
                     plan_warnings, read_plan_file, write_plan_file)
from ad.vcs import (add_paths, changed_since, covered, dirty_files, git, git_top, has_commit, head, ignored_files, lit,
                    untracked)
from ad.checks import check_unrunnable, run_checks, tail
from ad.runs import (fail_item, item_commits, items_by_id, left_behind, outside_root, plan_runs, prompt_for,
                     result_path, review_due, restored, settle_runs, shelve, start_review, start_runs, task_checks,
                     unchanged_note)


def cmd_start(a):
    root = os.path.realpath(a.root)
    if not os.path.isdir(root):
        raise Fail("bad_input", f"no folder {root}", 2)
    statement = read_words(a.statement, a.statement_file, "statement")
    here = saved_tasks(root)
    if here and not a.separate:  # before anything is read or made: a second task redoes work, or hides the first
        raise Fail("task_exists", f"{root} already holds {len(here)} saved task(s):\n" + "\n".join(
            f"- {t.dir}: {s['status']}, \"{s['question']}\", items "
            + (", ".join(f"{it['id']} {shown(it)}" for it in s["items"] if it["status"] != "dropped") or "none")
            for t, s in here), 1, "needs_fix",
            f"run {cmd_line(here[-1][0], 'status')} and compare the user's message with its requirements. When the "
            "message continues that job (the same files or goal, more of the same work, a part left out, a "
            f"follow-up on its result), extend that task: add the new requirements and items to "
            f"{here[-1][0].plan_path} (keep what is there) and run "
            f"{cmd_line(here[-1][0], 'plan', '--request-file', '<file with the new message, verbatim>')}, then "
            f"{cmd_line(here[-1][0], 'next')}. Only when it is a separate job, which none of that task's "
            "requirements or files has to do with, rerun this start command with --separate added")
    plan = read_plan_file(a.plan)
    top = git_top(root)
    if top and not has_commit(top):  # items are restored to, and committed on top of, the last commit
        raise Fail("no_commit", f"the git repository {top} has no commit yet", 1, "needs_user",
                   "ask the user to make a first commit (`git commit --allow-empty -m init` is enough), "
                   "then rerun start")
    timeout = plan.get("check_timeout_s") or CHECK_TIMEOUT_S
    if type(timeout) is not int or timeout < 1:
        raise Fail("plan_invalid", f"check_timeout_s must be a whole number of seconds, 1 or more, not {timeout!r}",
                   2, "needs_fix", "fix check_timeout_s in the plan, or leave it out, then rerun start")
    max_parallel, max_layer, config_problems = resolve_max_parallel(a.max_parallel, plan, root, top)
    if max_parallel is None:  # the first layer that is set cannot be used; its problem is the first one listed
        # the flag and the plan are the coordinator's own input; the other layers belong to the user's machine
        mine = {"flag": "pass --max-parallel", "plan": "give the plan's max_parallel"}.get(max_layer)
        raise Fail("plan_invalid" if max_layer == "plan" else "bad_input", config_problems[0], 2,
                   "needs_fix" if mine else "needs_user",
                   f"{mine} an integer from 1 to {MAX_PARALLEL_LIMIT}, or leave it out, then rerun start" if mine
                   else "ask the user to fix or remove that setting, then rerun start; "
                        f"python3 {shlex.quote(SCRIPT)} doctor --root {shlex.quote(root)} lists every layer")
    stamp = _dt.datetime.now().strftime("%Y%m%d")
    slug = re.sub(r"[^a-z0-9]+", "-", str(plan.get("question") or "task").lower()).strip("-")[:40] or "task"
    base = os.path.join(root, TASK_DIR, f"{stamp}-{slug}")
    tdir, n = base, 1
    while os.path.exists(tdir):
        n += 1
        tdir = f"{base}-{n}"
    st = {"schema_version": SCHEMA, "version": VERSION, "task_id": os.path.basename(tdir), "root": root,
          "git_top": top, "statement": statement, "question": "", "requirements": [], "check_cmd": [],
          "check_timeout_s": timeout, "mode": a.mode,
          "max_parallel": max_parallel, "max_parallel_layer": max_layer,
          "review": a.review, "review_state": "none", "auto_fixes": 0,
          "status": "active", "stop": None, "questions": [], "decisions": [], "items": [], "runs": [],
          "base_head": head(top) if top else None, "started_at": _now(), "updated_at": None, "mark": None,
          "unattended": a.unattended}
    planned = sorted({f for raw in plan_items(plan) if isinstance(raw, dict)
                      for f in (_norm_path(x) for x in _list(raw.get("files")))})
    found = [f for f in planned if os.path.lexists(os.path.join(root, f))]
    # A plan of new files only (notes, a report) is taken when the root holds something else the plan names: a
    # path in `protect`, or in a goal or a check. With nothing of the plan there, the root is most likely wrong.
    if planned and not found and not a.new_files and not any(
            os.path.lexists(os.path.join(root, p)) for p in named_paths(plan) if not os.path.isabs(p)):
        raise Fail("files_not_found", f"none of the planned files exist under {root}, and nothing else the plan "
                   f"names (in `protect`, a goal or a check) is there either: {', '.join(planned[:6])}", 1,
                   "needs_fix", "if the request's files are in another folder, rerun start with that folder as "
                   "--root (file paths start there). If this is the right folder and every planned file is new, "
                   "rerun exactly: " + " ".join(["python3", shlex.quote(SCRIPT)]
                                                + [shlex.quote(x) for x in a.argv] + ["--new-files"]))
    for f in found:  # git sees nothing inside a repository nested below the root's own
        inner = git_top(os.path.dirname(os.path.join(root, f.rstrip("/"))) or root)
        if inner != top:
            raise Fail("nested_repo", f"{f} is in another git repository, {inner}", 1, "needs_fix",
                       f"rerun start with --root {inner} and file paths that start there")
    if top:
        refuse_ignored(root, planned, "start")
        st["start_dirty"] = dirty_files(top, root)  # an item over one of these is held back, not started: hold_dirty
        st["start_dirty_out"] = dirty_files(top, root, outside=True)
    os.makedirs(tdir)
    task = Task(tdir)
    try:
        keep_checks(task, a.plan)
        out = apply_plan(st, plan, task)
    except Exception:  # a refused plan, or a fault in reading it: either way no task was made
        # lint: no-dry-run: removes only the task folder this call created a moment ago
        shutil.rmtree(tdir, ignore_errors=True)
        with _quiet():
            # lint: no-dry-run: rmdir removes the state folder only when it is empty
            os.rmdir(os.path.dirname(tdir))
        raise
    with open(os.path.join(root, TASK_DIR, ".gitignore"), "w", encoding="utf-8") as f:
        f.write("*\n")  # task state, logs and worktrees stay out of the user's commits and stashes
    task.save(st)
    task.event("engaged", None, {"statement": statement, "version": VERSION})
    task.event("plan_changed", None, out)
    warnings = out.get("warnings")
    out = {"task_dir": tdir, "plan": task.plan_path, "max_parallel": max_parallel,
           "max_parallel_layer": max_layer, **({"config_problems": config_problems} if config_problems else {}),
           **locked(task, lambda s: advance(task, s))}
    if warnings:
        out["warnings"], out["next"] = warnings, warned(task, warnings, out["next"])
    if not top:
        out["no_git"] = (f"{root} is not in a git repository: nothing is committed and no file is put back when "
                         "an item fails; items that write take turns, and `done` runs each item's check only")
    if top:  # the user did not start this by name, so say where the commits go before the first one is made
        branch = git(top, "symbolic-ref", "-q", "--short", "HEAD", check=False).stdout.strip()
        out["commits"] = (f"Each item will be committed when it is finished, on {f'branch {branch}' if branch else 'the detached HEAD'}"
                          f" of {top}, one commit per item; nothing is pushed.")
        out["next"] = (f"before anything else, write the user one line that names the branch: \"{out['commits']}\" "
                       "Then " + out["next"])
        loose = sorted(p for p in st["start_dirty"] if not covered(p, planned))
        if loose and a.mode != "main_session":
            out["in_place"] = {"files": names(loose, 5), "note": IN_PLACE}
        held = [{"item": it["id"], "files": it["block"]["files"]} for it in task.load()["items"]
                if it["status"] == "blocked" and it["block"]["kind"] == "dirty"]
        if held and out.get("action") != "stop":
            out["held"] = held
            out["next"] = ("tell the user that the items in `held` are not started, because their files have "
                           "uncommitted changes that an item would commit as its own or lose, and that the other "
                           "items go ahead; the task stops for those items at the end. Never commit, stash or undo "
                           "those changes yourself. Also, " + out["next"])
    return out


# said at `start`, and with each round it applies to
IN_PLACE = ("these files under the root are not committed. An executor that works at the same time as another gets "
            "a copy that holds committed files only, where it would not find them: so while they are there, the "
            "items that write run one after the other in the main folder (the next of them starts at the next "
            "`next`); items that only read still run at the same time. Nothing for you to do; never commit the "
            "user's files yourself")


def keep_checks(task, plan_path):
    """Copy the folder `checks/` beside a plan file into the task folder. A `check_cmd` names a script in it as
    `{checks}/<name>`; kept here, it is still there in a later session and in every worktree."""
    # ponytail: a check script can be rewritten after its check failed, which `check_locked` does not see.
    # Upgrade path: hash the scripts into the state when a check fails.
    src = os.path.join(os.path.dirname(os.path.abspath(plan_path)), "checks") if plan_path != "-" else None
    dest = os.path.join(task.dir, "checks")
    if src and os.path.isdir(src) and os.path.realpath(src) != os.path.realpath(dest):
        shutil.copytree(src, dest, dirs_exist_ok=True)


def to_extend(st):
    """The finished items that no `plan` has followed yet and that the plan is looked at again after: an
    `extend_plan` item, and any item whose executor reported a discovery (`done --found`)."""
    return [it for it in st["items"] if it["status"] == "done" and (it.get("extend_plan") or it.get("found"))
            and not it.get("extended")]


def extend_action(task, st, items):
    """The plan was written before these items' results existed: the coordinator reads them and plans the rest."""
    by = items_by_id(st)
    ids = {it["id"] for it in items}
    found = [{"id": it["id"], "title": it["title"], "found": it["found"]} for it in items if it.get("found")]
    if found and not any(it.get("extend_plan") for it in items):
        # an executor met something the plan did not know: the plan is looked at again before anything starts
        return {"action": "extend_plan", "items": sorted(ids, key=int), "found": found, "plan": task.plan_path,
                "left": [{"id": o["id"], "title": o["title"]} for o in st["items"]
                         if o["status"] in ("pending", "blocked")],
                "next": "`found` is what the finished work met that the plan did not know: no item starts until "
                        "the plan is looked at again. 1. Read `found` and `left`, and nothing else: do not do an "
                        f"item's work. 2. If it changes the work still to come, edit {task.plan_path}: change the "
                        "goal of an item in `left`, drop one with `\"status\": \"dropped\"`, or add an item for "
                        "work nobody planned (an `id` of your own, \"n1\"; finished work is changed by a new "
                        f"item, never by an edit). Then {cmd_line(task, 'plan')}, then {cmd_line(task, 'next')}. "
                        f"3. If the plan stands as it is: {cmd_line(task, 'plan', '--stands')}"}
    read = [f for it in items for f in ([os.path.normpath(os.path.join(st["root"], f)) for f in it["files"]]
                                        or [result_path(task, it)])]
    waits = [o for o in st["items"] if o["status"] in ("pending", "blocked") and ids & set(o["depends"])]
    said = ", ".join(f"{i} ({by[i]['title']})" for i in sorted(ids, key=int))
    return {"action": "extend_plan", "items": sorted(ids, key=int), "read": read, "plan": task.plan_path,
            **({"found": found} if found else {}),
            "waiting": [{"id": o["id"], "title": o["title"]} for o in waits],
            "next": f"item {said} is finished, and the "
                    "plan was written before its result existed: no item starts until the plan is extended. "
                    f"1. Read {names(read)}, and nothing else: do not read the sources or do an item's work. "
                    f"2. Edit {task.plan_path}: give each item in `waiting` a goal that names the sources it "
                    "reads, by path; split one that has more than one deliverable, or more sources than one "
                    "executor reads in one sitting (about a dozen documents), into one item per deliverable or "
                    "source group, each with its own `files` and check; give a new item an `id` of your own "
                    "(\"n1\") and put that id in the `depends` of the item that needs its result. "
                    f"3. Run {cmd_line(task, 'plan')}, then {cmd_line(task, 'next')}. Only when the result shows "
                    f"that the plan stands as it is: {cmd_line(task, 'plan', '--stands')}"}


def saved_tasks(root):
    """[(Task, state)] of the tasks saved under this root that are still the method's, oldest first."""
    out, folder = [], os.path.join(root, TASK_DIR)
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        t = Task(os.path.join(folder, name))
        try:
            s = t.load()
        except (Fail, OSError, ValueError):
            continue  # not a task folder, or a state that cannot be read
        if isinstance(s, dict) and s.get("status") != "handed_back" and isinstance(s.get("items"), list):
            out.append((t, s))
    return sorted(out, key=lambda x: x[1].get("updated_at") or x[1].get("started_at") or "")


def warned(task, warnings, nxt):
    """The `next` of a `start` or `plan` that printed warnings. They are printed this once."""
    return (f"the plan has {len(warnings)} warning(s), in `warnings`, printed this once. Each says what to change: "
            f"when one is right, fix {task.plan_path} and run {cmd_line(task, 'plan')} before the first item is "
            "worked on; when one is wrong, carry on. Then " + nxt)


def hold_dirty(task, st):
    """An item restores its files to the last commit when it fails and commits them whole when it passes. So an
    item that has not started is not handed out while one of its files has an uncommitted change that is not
    this task's half-made work: it is blocked (`dirty`), the other items go ahead, and the task stops for it
    when nothing else can run. Once the files are clean the item is pending again."""
    if not st["git_top"]:
        return
    dirty, before = dirty_files(st["git_top"], st["root"]), st.get("start_dirty", {})
    # what an executor of this task changed in another item's files, left there for that item (`leave_for_owner`)
    dirty = {p: h for p, h in dirty.items() if st.get("left", {}).get(p) != h}
    # files of items that have run before and are still open may hold their own unfinished work
    begun = [f for it in st["items"] if it["status"] not in ("done", "dropped", "failed")
             and (it["tries"] or it["run"]) for f in it["files"]]
    for it in st["items"]:
        held = it["status"] == "blocked" and it["block"]["kind"] == "dirty"
        if not held and not (it["status"] == "pending" and it["files"] and not it["tries"] and not it["run"]):
            continue
        # a new untracked file counts only when it was there at the start: later ones are other items' output
        clash = sorted(p for p, h in dirty.items() if covered(p, it["files"]) and not covered(p, begun)
                       and (p in before or not untracked(h)))
        if clash and not held:
            it.update(status="blocked", block={"kind": "dirty", "files": clash,
                                               "text": f"{names(clash)} has uncommitted changes"})
            task.event("item_blocked", it["id"], it["block"])
        elif clash:
            it["block"].update(files=clash, text=f"{names(clash)} has uncommitted changes")
        elif held:
            it.update(status="pending", block=None)
            task.event("item_released", it["id"], {"reason": "its files have no uncommitted changes now"})


def refuse_ignored(root, files, command):
    """An item's `done` sees a change through git status, which leaves ignored files out: an item over an ignored
    file could never show its work or commit it."""
    ignored = ignored_files(root, files)
    if ignored:
        raise Fail("ignored_files", f"git ignores these planned files, so an item could never commit them: "
                   f"{names(ignored)}", 1, "needs_fix",
                   "take them out of the items' `files` (build output is made by a check, not committed by an "
                   "item); if one really is the item's work, ask the user to stop ignoring it (.gitignore); "
                   f"then rerun {command}")


def handed_back_next(left):
    if not left:
        return None
    return ("tell the user that `worktrees_left` lists what this task leaves in the repository: each entry is a "
            "git worktree, a folder that holds a run's unfinished work, and its branch. The user may remove them "
            "with `git worktree remove --force <worktree>` and `git branch -D <branch>` once nothing in them is "
            "wanted; do not remove them yourself. Then ")


def advance(task, st):
    """The next action for the coordinator; settles returned runs and starts new ones. Caller holds the lock."""
    t = shlex.quote(task.dir)
    nxt = cmd_line(task, "next")
    if st["status"] in ENDED:
        return summary(task, st)
    if st["status"] == "handed_back":
        left = left_behind(st)
        return {"action": "none", **({"worktrees_left": left} if left else {}),
                "next": (handed_back_next(left) or "") + "the task was handed back; stop using this method"}
    if st["status"] == "stopped":
        return stop_action(task, st)
    unasked = [q for q in st["questions"] if q["answer"] is None and not q["asked"] and q["origin"] == "plan"]
    if unasked:
        for q in unasked:
            q["asked"] = True
            task.event("question_asked", q["id"], {"type": q["type"], "round": 1})
        task.save(st)
        return {"action": "ask", "questions": [qview(q) for q in unasked],
                "plan_items": [{"id": it["id"], "title": it["title"], "files": it["files"]}
                               for it in st["items"] if it["status"] != "dropped"],
                "next": "ask all of these in one question, each labelled with its type and default (the default of a "
                        "`user_only` question is your guess: say so, and never offer it as a value to take), with "
                        f"`plan_items` in the prompt; record each reply with {answer_cmd(task)} "
                        f"(or `answer --defaults` when the user accepts them), then {nxt}. {USER_WORDS} "
                        f"{unasked_defaults(task)}"}
    # an `approval` question may stay open: its items wait, the rest goes ahead, and the task stops for it
    unanswered = [q["id"] for q in st["questions"] if q["answer"] is None and q["origin"] == "plan"
                  and q["type"] != "approval"]
    if unanswered:
        raise Fail("open_questions", f"{', '.join(unanswered)} have no answer yet", 1, "needs_user",
                   f"record the user's replies with `answer`, or `answer --defaults`, then {nxt}. "
                   + unasked_defaults(task))
    review_run = next((r for r in st["runs"] if r["status"] == "active" and r["kind"] == "review"), None)
    closed, stop = settle_runs(task, st)
    if stop:
        return do_stop(task, st, stop["condition"], stop["detail"])
    out = {}
    patches = [r["outside"] for r in closed if r.get("outside")]
    if patches:
        out["outside_changes"] = {"patches": patches, "note": "an executor changed tracked files that belong to "
                                  "no item; the changes did not land and are saved in these patches. Their paths "
                                  f"start at the top of the repository: to reuse one, run `git apply` in "
                                  f"{st['git_top']} (from a folder below it, git skips the files outside that "
                                  "folder without an error)"}
    kept = [k for r in closed for k in r.get("kept_files", [])]
    if kept:
        out["kept_files"] = {"files": kept, "note": "a run made these new files, which belong to no item, and "
                             "they could not be put in the main folder (`why`); each is saved at `kept`, or lost "
                             "when `kept` is null. Tell the user"}
    if review_run:
        path = os.path.join(task.dir, "review.md")
        if os.path.isfile(path):
            st["review_state"] = "done"
            task.event("review_done", review_run["id"])
            out["review"] = path
        else:
            st["review_state"] = "none" if st.get("review_tries", 0) < 1 else "missing"
            st["review_tries"] = st.get("review_tries", 0) + 1
    round_items = [items_by_id(st)[i] for r in closed for i in r["items"]]
    if unchanged_note(round_items):
        out["unchanged"] = unchanged_note(round_items)
    landed = [it["id"] for it in round_items if it["status"] == "done"]
    hold_dirty(task, st)
    if to_extend(st):  # before any other item starts, and before the task checks judge a plan that is not whole
        task.save(st)
        return {**out, **extend_action(task, st, to_extend(st))}
    # The task checks judge the whole task, so they run when no item is left to do: a round with items going
    # back for another try, or with a later item still to come (the one that writes what a check looks for),
    # is not checked yet. Otherwise a fix item is made for work that an item of the plan does anyway.
    # With nobody to reply and an item kept unverified, a failing task check gets no fix item: nobody can
    # settle what the item disputes, so `finish` runs the check once and the summary carries its result.
    if round_items and not any(it["status"] in ("pending", "running", "blocked") for it in st["items"]) \
            and any(it["status"] == "done" and it["files"] for it in st["items"]) \
            and not (unattended(st) and unverified_items(st)):
        failed = task_checks(task, st, f"task-{len(st['runs'])}")
        if failed:
            command, code, log = failed
            st["check_failed"] = True
            if unattended(st) and st["task_check"]["kind"] == "broken":
                # no fix item makes a command run that cannot run, and nobody is there to allow another check
                return do_stop(task, st, "task_checks_failed", f"task check `{command}` did not run: "
                                                               f"{st['task_check']['why']}; log {log}")
            if st["auto_fixes"] >= AUTO_FIXES:
                return do_stop(task, st, "task_checks_failed", f"`{command}` still fails after {AUTO_FIXES} fix "
                                                               f"items; log {log}")
            st["auto_fixes"] += 1
            files = sorted({f for i in landed for f in items_by_id(st)[i]["files"]})
            fix = {"id": str(max(int(i["id"]) for i in st["items"]) + 1),
                   "title": f"Fix the task checks ({st['auto_fixes']})",
                   "goal": f"The task check `{command}` exits {code} after items "
                           f"{', '.join(landed)} landed. Make it pass without undoing "
                           f"what those items added. {WRONG_CHECK} Log tail:\n{tail(log, 15)}",
                   "covers": [], "files": files, "check_cmd": list(st["check_cmd"]), "check": [], "needs": [],
                   "depends": [], "skill": None, "status": "pending", "tries": 0, "notes": [], "commit": None,
                   "result": None, "block": None, "run": None, "failure": None, "origin": "task_checks"}
            st["items"].append(fix)
            task.event("fix_added", fix["id"], {"command": command, "log": log})
            write_plan_file(task, st)
    groups = plan_runs(st)
    if groups:
        runs = start_runs(task, st, groups)
        task.save(st)
        if runs[0]["self"]:
            return {**out, "action": "do_yourself", "items": runs[0]["items"], "brief": runs[0]["brief"],
                    "next": f"read the brief and do its items yourself, then {nxt}"}
        if st.get("in_place"):
            out["in_place"] = {"files": st["in_place"], "note": IN_PLACE}
        return {**out, "action": "dispatch",
                "runs": [{"run": r["id"], "items": r["items"], "prompt": prompt_for(r["brief"])} for r in runs],
                "next": f"start exactly {len(runs)} executor(s), one per prompt, in the foreground and all at once; "
                        "pass each prompt unchanged (it is one executor's whole job, never shared or split); "
                        f"when every one has replied, {nxt}. While they work, change no file yourself and do not run "
                        "`next`: it would hand their items out again. If you cannot start an executor and wait for "
                        "its reply, do each brief yourself, one after the other, in the folder it names, then "
                        f"{nxt}"}
    blocked = [it for it in st["items"] if it["status"] == "blocked"]
    live_needs = {q for it in st["items"] if it["status"] in ("pending", "blocked") for q in it["needs"]}
    waiting = [q for q in st["questions"] if q["answer"] is None and q["id"] in live_needs]
    if blocked or waiting:
        # with nobody to reply, a fix item that asks about the failed task check ends the run as a failed check
        ends = unattended(st) and st.get("task_check") and any(it.get("origin") == "task_checks" for it in blocked)
        return do_stop(task, st, "task_checks_failed" if ends else "needs_user", "; ".join(
            ([f"task check `{st['task_check']['command']}` fails: {st['task_check']['why']}"] if ends else [])
            + [q["id"] + (" (approval: only the user's reply answers it)" if q["type"] == "approval" else "")
             + f": {q['text']}" for q in waiting]
            + [f"item {it['id']} is not started: {it['block']['text']} that are not this task's work; the user "
               "has to commit, stash or undo them" for it in blocked if it["block"]["kind"] == "dirty"]
            + [f"item {it['id']} asks approval: {it['block']['text']}" for it in blocked
               if it["block"]["kind"] == "approval"]))
    for it in st["items"]:  # nothing can start: what is left waits on failed work
        if it["status"] == "pending":
            fail_item(task, st, it, "it waits on work that cannot finish")
    if review_due(st):
        brief = start_review(task, st)
        task.save(st)
        return {**out, "action": "review", "prompt": prompt_for(brief),
                "next": "tell the user now that the work has landed and its checks pass, with a review still to "
                        f"come; then start one read-only executor with the prompt, in the foreground (or, with no "
                        f"way to start one, do the brief yourself); when its file is written, {nxt}: the reply to "
                        "the brief is never your message to the user"}
    task.save(st)
    if "review" in out:
        return {**out, "action": "finish",
                "next": "read the review. A finding to fix is one that leaves a requirement unmet or a result "
                        "wrong; wording, format and style are named gaps for the report, not items. Put the "
                        "findings to fix on one finished item's files into one new item, titled `Fix <that "
                        f"item's title>`, in {task.plan_path}, run {cmd_line(task, 'plan')}, then {nxt}; with "
                        f"nothing to fix, {cmd_line(task, 'finish')}"}
    return {**out, **finish_now(task, st)}


def unasked_defaults(task):
    """What an unattended run does with the question round: it acts on the defaults and records that nobody
    confirmed them, so the summary lists them. A question with no default stays open."""
    return ("With nobody to reply (an unattended run), do not ask: "
            f"{cmd_line(task, 'answer', '--defaults', '--source', 'default_unconfirmed')} records the defaults as "
            "not confirmed by the user, except an `approval` question (a step that deletes or cannot be undone): "
            "it stays open, the items that need it are not started, the rest goes ahead, and at the stop that "
            "names it you end your turn and report. If any other question has no default, end your turn and "
            f"report it. When this is not enough: {os.path.join(REFS, 'unattended-questions.md')}")


def answer_cmd(task):
    """The command that records the user's own reply. Without `--source user` an answer to a `user_only` question
    is taken for the agent's guess."""
    return cmd_line(task, "answer", "--id", "<Q>", "--source", "user", "--text", shlex.quote("<the user's reply>"))


def qview(q):
    return {k: q.get(k) for k in ("id", "type", "text", "default", "because")}


def do_stop(task, st, condition, detail):
    st["status"], st["stop"] = "stopped", {"condition": condition, "detail": detail, "at": _now()}
    for q in st["questions"]:
        if q["answer"] is None and not q["asked"]:
            q["asked"] = True
            task.event("question_asked", q["id"], {"type": q["type"], "round": 2})
    task.event("stopped", None, {"condition": condition, "detail": detail})
    task.save(st)
    return stop_action(task, st)


def stop_action(task, st):
    stop = st["stop"]
    approvals = [it["id"] for it in st["items"] if it["status"] == "blocked" and it["block"]["kind"] == "approval"]
    how = [f"record the user's answers with {answer_cmd(task)}"]
    if approvals:
        how.append(f"then {cmd_line(task, 'resume', '--approve', '<ids>', '--deny', '<ids>')} as the user said")
    else:
        how.append(f"then {cmd_line(task, 'resume')}")
    shelved = [it["id"] for it in st["items"] if it.get("shelved") and it["status"] in ("blocked", "pending")]
    if shelved:
        how.append(f"but when the user says to keep an item's work as it is without settling its question (item "
                   f"{', '.join(shelved)}), {cmd_line(task, 'resume', '--keep', '<ids>')} instead: the work is put "
                   "back and committed, the item is done but not verified, and the rest carries on")
    if any(it["status"] == "blocked" and it["block"]["kind"] == "dirty" for it in st["items"]):
        how.insert(0, "an item that is not started for uncommitted changes starts after the user has committed, "
                      "stashed or undone them: never commit, stash, undo or copy them away yourself, and do not "
                      "do that item's work another way")
    check = st.get("task_check") if stop["condition"] == "task_checks_failed" else None
    unverified = unverified_view(st)
    ended = ({"done": [{k: it[k] for k in ("id", "title", "commit")} for it in st["items"]
                       if it["status"] == "done" and not it.get("unverified")],
              "next": "nobody can reply, so the run ends here: ask nothing and do not wait. Your last message is "
                      "the result: say first that the task check FAILED and which of the two it is (`task_check."
                      "kind`: `broken`, the check did not run, so it says nothing about the work; `fails`, it ran "
                      "and the work does not pass it), with its command and `output`; then the items in `done` "
                      "with their commits, each open question as what an executor says about the check and not "
                      "as settled, and that the task is not marked. Do not change the check or the work to make "
                      "it pass, and do not run mark. For a later session with the user: " + ", ".join(how)
                      + f". More, if you need it: {os.path.join(REFS, 'unattended-stop.md')}."}
             if check and unattended(st) else {})
    return {"action": "stop", "condition": stop["condition"], "detail": stop["detail"],
            "questions": [qview(q) for q in st["questions"] if q["answer"] is None], "approvals": approvals,
            **({"task_check": {**check, "output": tail(check["log"], 15)}} if check else {}),
            **({"unverified": unverified} if unverified else {}), **ended,
            "next": (ended.get("next") or
                     "tell the user what the stop needs, all in one message, and wait for the reply; never approve "
                     "a step yourself. After the reply: " + ", ".join(how) + f". {USER_WORDS} Or, " + UNATTENDED)
                    .rstrip(".") + (f". In that message: {UNVERIFIED_SAY}" if unverified else "")}


# said wherever a run ends with unverified items
UNVERIFIED_SAY = ("Say plainly, near the top, that the task is NOT complete: name each item in `unverified`, why it "
                  "is not verified (`why`), and that its changes are in the workspace (in its `commit`; a file in "
                  "`uncommitted` is changed and not committed). Never say that such an item passed its check.")


def shown(it):
    """An item's status as the output gives it: `unverified` for work that is kept without a check that passed."""
    return "unverified" if it["status"] == "done" and it.get("unverified") else it["status"]


def unverified_view(st):
    return [{"id": it["id"], "title": it["title"], "commit": it["commit"],
             **{k: it["unverified"].get(k) for k in ("kind", "why", "uncommitted")}} for it in unverified_items(st)]


def cmd_next(task, a):
    return locked(task, lambda st: advance(task, st))


def cmd_plan(task, a):
    plan = read_plan_file(a.file or task.plan_path)
    request = read_words(a.request, a.request_file, "request") if a.request or a.request_file else None

    def go(st):
        reopened = st["status"] in ENDED or st["status"] == "stopped"
        if reopened and not request:
            raise Fail("task_complete", "the task is complete; `mark --mark reworked` reopens it", 1, "needs_fix",
                       "for a new request from the user that continues this job, add its requirements and items "
                       f"to {task.plan_path} and run "
                       f"{cmd_line(task, 'plan', '--request-file', '<file with the new request, verbatim>')}; for the "
                       "user's rework of this result, mark --mark reworked --reason \"<reason>\"; another job is "
                       "a new task (start)")
        was = st["status"]
        if was == "stopped":  # the user's new request: the new items run, and what the stop waited for stops it again
            st.update(status="active", stop=None)
        elif reopened:  # the user's new request continues this job: the task is open again, with no mark
            st.update(status="active", review_state="none", mark=None)
        extend = to_extend(st)
        if any(it.get("extend_plan") for it in extend):  # planned again from here: its warnings are all said again
            st["warned"] = []
        keep_checks(task, a.file or task.plan_path)
        cap = plan.get("max_parallel")  # read once, at start: a stale plan file must not undo a tune
        if cap is not None and cap != st["max_parallel"]:
            raise Fail("plan_invalid", f"the plan file sets max_parallel {cap!r}; the task has "
                       f"{st['max_parallel']} and `plan` does not change it", 2, "needs_fix",
                       "take max_parallel out of the plan file and rerun; to change the task's value run "
                       + cmd_line(task, "tune", "--max-parallel", "N"))
        if st["git_top"]:
            # An item restores its files to the last commit when it fails and commits them whole when it
            # passes, so a file with someone else's uncommitted change must not come under a new item. (A new
            # item over a file that already holds an item back passes here and is held back too: hold_dirty.)
            by = items_by_id(st)
            owned = [f for it in st["items"] if it["status"] not in ("done", "dropped") for f in it["files"]]
            wanted = [_norm_path(f) for raw in plan_items(plan)
                      if isinstance(raw, dict) and raw.get("status") != "dropped"
                      and by.get(str(raw.get("id")), {}).get("status") != "done" for f in _list(raw.get("files"))]
            clash = sorted(p for p in dirty_files(st["git_top"], st["root"])
                           if covered(p, wanted) and not covered(p, owned))
            if clash:
                raise Fail("dirty_files", f"files the plan gives to an item have uncommitted changes: "
                           f"{names(clash)}", 1, "needs_user",
                           "ask the user to commit, stash or undo them (never undo a change you did not make), "
                           "then rerun plan")
            refuse_ignored(st["root"], sorted(set(wanted)), "plan")
        out = apply_plan(st, plan, task)
        if request:  # from here on, a brief names the items finished before as done, not to be done again
            st.setdefault("requests", []).append({"text": request, "at": _now()})
            out.pop("warnings", None)
            fresh = [w for w in plan_warnings(st) if w not in st.get("warned", [])]  # now with the request's words
            st["warned"] = st.get("warned", []) + fresh
            out.update({"warnings": fresh} if fresh else {})
            task.event("extended", None, {"request": request, "reopened": reopened, "was": was})
        if extend and not (a.stands or out["added"] or out["edited"] or out["dropped"]):
            task.event("plan_changed", None, out)
            task.save(st)
            return {**out, "extended": False, "next": "nothing in the plan changed, so the items that wait on item "
                    f"{', '.join(it['id'] for it in extend)} are still not started. " + extend_action(task, st, extend)["next"]}
        for it in extend:
            it["extended"] = True
        task.event("plan_changed", None, out)
        task.save(st)
        if out.get("ignored_edits"):
            return {**out, "next": f"the edits to items {', '.join(out['ignored_edits'])} were not applied: an item "
                                   "that is running or done is not edited. Give a running item new direction with "
                                   f"{cmd_line(task, 'annotate', '--item', '<id>', '--note', shlex.quote('<direction>'))}"
                                   f", and change finished work with a new item; then {cmd_line(task, 'next')}"}
        if out.get("warnings"):
            return {**out, "next": warned(task, out["warnings"], cmd_line(task, "next"))}
        return {**out, "next": cmd_line(task, "next")}
    return locked(task, go)


def cmd_tune(task, a):
    def go(st):
        if not usable_max_parallel(a.max_parallel):
            raise Fail("bad_input", f"max_parallel must be an integer from 1 to {MAX_PARALLEL_LIMIT}", 2)
        old = st["max_parallel"]
        st["max_parallel"], st["max_parallel_layer"] = a.max_parallel, "tune"
        task.save(st)
        task.event("tune", None, {"max_parallel": a.max_parallel, "previous": old})
        # `next` closes the active runs and charges each unfinished item a try, so it must wait for them
        wait = (" once every executor of the active runs has replied; the new value applies to the round it starts"
                if any(r["status"] == "active" for r in st["runs"]) else "")
        return {"max_parallel": a.max_parallel, "previous": old, "next": cmd_line(task, "next") + wait}
    return locked(task, go)


def cmd_answer(task, a):
    def go(st):
        qs = {q["id"]: q for q in st["questions"]}
        if a.defaults:
            # the user accepted the defaults, or (default_unconfirmed) nobody was there to ask
            source = "default_unconfirmed" if a.source == "default_unconfirmed" else "default_accepted"
            if source == "default_unconfirmed" and st["status"] == "stopped":
                raise Fail("task_stopped", "the task is stopped, and a default that nobody confirmed does not "
                           "clear a stop", 1, "needs_user", stop_action(task, st)["next"])
            todo = [(q, q["default"], source) for q in st["questions"]
                    if q["answer"] is None and q["default"]
                    and not (source == "default_unconfirmed" and q["type"] == "approval")]
        else:
            if a.id not in qs:
                raise Fail("bad_input", f"no question {a.id}; questions are {', '.join(qs) or 'none'}", 2)
            if a.text is None:
                raise Fail("bad_input", "give --text, or --defaults", 2)
            if a.source == "default_unconfirmed" and qs[a.id]["type"] == "approval":
                raise Fail("approval_needed", f"{a.id} is an approval question: it is answered by the user, never "
                           "by a default that nobody confirmed", 1, "needs_user",
                           f"leave it open and run {cmd_line(task, 'next')}: the items that need it are not "
                           "started and the rest goes ahead; at the stop that names it, " + UNATTENDED)
            # Only the user's own words are the user's answer. A `user_only` question (a name, a date, an amount)
            # answered without `--source user` holds a value the agent chose: recorded, and reported, as a guess.
            guess = a.source is None and qs[a.id]["type"] == "user_only"
            if guess and st["status"] == "stopped":
                raise Fail("task_stopped", f"{a.id} is a `user_only` question and the task is stopped: a value "
                           "that is not the user's own reply does not clear a stop", 1, "needs_user",
                           f"when --text is what the user replied, word for word, rerun with --source user; "
                           "otherwise " + stop_action(task, st)["next"])
            todo = [(qs[a.id], a.text, "default_unconfirmed" if guess else a.source or "user")]
        out = []
        for q, text, source in todo:
            changed = q["answer"] is not None and q["answer"] != text
            affected = [it["id"] for it in st["items"] if q["id"] in it["needs"] and it["status"] == "done"]
            q.update(answer=text, answer_source=source, guess=not a.defaults and guess)
            if changed:
                q["changed_at"] = _now()
                q["affected"] = sorted(set(q["affected"]) | set(affected), key=int)
            for it in st["items"]:
                if it["status"] == "blocked" and it["block"].get("question") == q["id"]:
                    it.update(status="pending", block=None)
            task.event("answered", q["id"], {"source": source, "changed": changed})
            out.append({"id": q["id"], "answer": text, "source": source, **({"affected": affected} if changed else {}),
                        **({"guess": "recorded as your guess, not as the user's answer: the report lists it as not "
                                     "confirmed. If --text is what the user replied, word for word, run the command "
                                     "again with --source user"} if q["guess"] else {})})
        task.save(st)
        waiting = any(it["status"] == "blocked" and it["block"]["kind"] == "approval" for it in st["items"])
        left = [q["id"] for q in st["questions"] if q["answer"] is None and q["type"] == "approval"] \
            if a.defaults and source == "default_unconfirmed" else []
        return {"answered": out, **({"left_open": left, "left_open_why": "an approval question is not answered "
                                     "by an unconfirmed default: its items are not started, and the task stops "
                                     "for it when the other items are finished"} if left else {}), "next": (cmd_line(task, "resume", "--approve", "<ids>", "--deny", "<ids>")
                                          + " as the user said" if waiting else cmd_line(task, "resume"))
                if st["status"] == "stopped" else cmd_line(task, "next")}
    return locked(task, go)


def cmd_annotate(task, a):
    def go(st):
        it = items_by_id(st).get(a.item)
        if it is None:
            raise Fail("bad_input", f"no item {a.item}; items are {', '.join(items_by_id(st)) or 'none'}", 2)
        if a.note is None:  # the script's own notes are plain strings
            return {"id": it["id"], "status": it["status"], "next": cmd_line(task, "next"),
                    "notes": [n if isinstance(n, dict) else {"text": n, "source": "script"} for n in it["notes"]]}
        note = " ".join(a.note.split())  # one line, so that a note cannot pass for another line of the brief
        if not 0 < len(note) <= 5000:
            raise Fail("bad_input", "--note must have 1 to 5,000 characters", 2)
        if it["status"] in ("done", "dropped"):
            raise Fail("bad_input", f"item {a.item} is {it['status']}, so no executor would read the note", 2)
        it["notes"].append({"text": note, "source": a.source, "at": _now()})
        task.event("annotated", it["id"], {"note": note, "source": a.source})
        task.save(st)
        return {"id": it["id"], "note_added": True, "next": cmd_line(task, "next"), **(
            {"warning": "the item is running, so only a retry of it reads the note"} if it["status"] == "running" else {})}
    return locked(task, go)


def cmd_done(task, a):
    st = task.load()
    it = items_by_id(st).get(a.id)
    if it is None:
        raise Fail("bad_input", f"no item {a.id}", 2)
    if it["status"] == "done":
        return {"id": it["id"], "status": "done", "commit": it["commit"], "next": next_in_run(task, st, it)}
    if it["status"] != "running":
        why = f" ({it['failure']})" if it["failure"] else ""
        raise Fail("not_running", f"item {a.id} is {it['status']}{why}, so it is not yours to finish now", 1,
                   "needs_fix", "skip it: " + next_in_run(task, st, it))
    run = next(r for r in st["runs"] if r["id"] == it["run"])
    first = next(i for i in run["items"] if items_by_id(st)[i]["status"] == "running")
    if first != it["id"]:  # two executors on one brief would commit each other's half-made edits
        raise Fail("out_of_order", f"item {first} comes before item {a.id} in this brief", 1, "needs_fix",
                   f"one executor does a brief's items in order: do item {first} first. If you were told to do "
                   "only part of the brief, change nothing and reply `this brief was given to several executors`")
    top = git_top(run["dir"]) if st["git_top"] else None
    mine, stray = [], []
    if top:
        # ponytail: new untracked files outside the item (build and test output, mostly) are left alone and
        # named, not refused; a source file created outside the plan shows in that list, uncommitted
        changed = changed_since(run["dir"], top, run["snapshot"])
        others = [f for o in st["items"] if o["status"] == "running" and o["run"] != run["id"]
                  and next(r for r in st["runs"] if r["id"] == o["run"])["dir"] == run["dir"] for f in o["files"]]
        outside = [p for p, h in changed.items() if not covered(p, it["files"]) and not untracked(h)
                   and not (not it["files"] and covered(p, others))]
        stray = [p for p, h in changed.items() if not covered(p, it["files"]) and untracked(h)
                 and p not in run.get("links", [])]
        beyond = outside_root(run, top)  # the repository outside the root, where no item has files
        outside += [p for p, h in beyond.items() if not untracked(h)]
        stray += [p for p, h in beyond.items() if untracked(h)]
        if outside:
            if not it["files"]:
                raise Fail("outside_files", f"item {a.id} is read-only, but these changed: {names(outside)}",
                           1, "needs_fix", "undo the changes you made and write only the result file; never "
                           "revert a change you did not make: if one of these is not yours, reply "
                           "`files changed that I did not change` and stop")
            # A changed file that is no other open item's becomes this item's: `done` goes on to the check.
            adopt, later, refuse = sort_outside(st, it, run, outside, {**changed, **beyond})
            if adopt:
                def take(s):
                    take_files(task, items_by_id(s)[a.id], adopt)
                    task.save(s)
                locked(task, take)
                take_files(task, it, adopt, event=False)
            if refuse:
                raise Fail("outside_files", f"item {a.id} may not change: "
                           + "; ".join(f"{p} ({why})" for p, why in list(refuse.items())[:20]), 1, "needs_fix",
                           refused_files_next(task, a.id))
        mine = [p for p in changed if covered(p, it["files"])] if it["files"] else []
        if it["files"] and not mine and not a.no_change:
            sha = landed_commit(run["dir"], st, it)
            if sha:
                return finish_item(task, it["id"], sha, None, found=a.found)
            raise Fail("no_changes", f"item {a.id}'s files are unchanged under {run['dir']}", 1, "needs_fix",
                       f"do the goal; if it truly needs no change, rerun with --no-change \"<why>\"")
    if not it["files"]:
        rp = a.result or result_path(task, it)
        if not os.path.isfile(rp) or not os.path.getsize(rp):
            raise Fail("no_result", f"item {a.id} has no result at {rp}", 1, "needs_fix",
                       f"write the result to {rp}, then run done again")
    attempt = it["tries"] + 1
    results = run_checks(task, it["check_cmd"], run["dir"], f"{it['id']}-{attempt}", st["check_timeout_s"])
    bad = next(((c, code, log) for c, code, log in results if code != 0), None)
    if bad:
        command, code, log = bad
        why = check_unrunnable(command, code, tail(log, 200)) if code is not None else None
        if why:
            raise Fail("check_broken", f"`{command}` could not run: {why}. This does not count as a try.\n"
                       f"{tail(log, 10)}", 1, "needs_fix",
                       f"if the command itself is wrong, {cmd_line(task, 'block', a.id, '--question', shlex.quote('the check `<cmd>` is wrong: <why>'))}")
        return fail_try(task, a.id, command, code, log, run, mine)
    sha = None
    if it["files"] and top and mine:
        sha = commit_item(run["dir"], st, it, mine)
    out = finish_item(task, it["id"], sha,
                      os.path.abspath(a.result) if a.result else None if it["files"] else result_path(task, it),
                      [f for f in it["files"] if top and not any(covered(p, [f]) for p in mine)], found=a.found)
    if it.get("also_changed"):
        out["also_changed"] = it["also_changed"]
        out["also_changed_note"] = "these files were in no item's `files`; they are now this item's and in its commit"
    if stray:
        out["not_committed"] = stray[:20]
    return out


def sort_outside(st, it, run, paths, changed):
    """The tracked files an item changed outside its `files`, by what happens to each: `adopt`, no other open
    item's, so it becomes this item's; `later` {path: item}, a file of an item still to come in the same run,
    left for that item's `done`; `refuse` {path: why}, another item's file, a path the plan protects, a path
    outside the root, or a deleted file."""
    adopt, later, refuse = [], {}, {}
    for p in paths:
        if st.get("left", {}).get(p) == changed.get(p):
            continue  # an earlier executor's change, left for the item that owns the file: not this item's
        owner = next((o for o in st["items"] if o["id"] != it["id"] and o["status"] in ("pending", "running", "blocked")
                      and covered(p, o["files"])), None)
        if p.startswith("../"):
            refuse[p] = "outside the task's root, where no item has files"
        elif covered(p, st.get("protect") or []):
            refuse[p] = "the plan's `protect` list says to leave it alone"
        elif owner and owner["status"] == "running" and owner["run"] == run["id"]:
            later[p] = owner["id"]
        elif owner:
            refuse[p] = f"it is a file of item {owner['id']}, {owner['title']}"
        elif changed.get(p, "").endswith("<missing>"):
            refuse[p] = "it was deleted, and deleting a file outside the item needs the user's approval"
        else:
            adopt.append(p)
    return adopt, later, refuse


def take_files(task, it, paths, event=True):
    """Add files the item changed, and that no other item owns, to the item: its `done` commits them, and
    `status` and the summary show them as `also_changed`."""
    it["files"] = it["files"] + [p for p in paths if p not in it["files"]]
    it["also_changed"] = sorted(set(it.get("also_changed") or []) | set(paths))
    if event:
        task.event("files_added", it["id"], {"files": list(paths)})


def refused_files_next(task, item_id):
    return ("for each file, do the first of these that fits. 1. The change belongs to another item's goal: undo "
            "it here and leave it to that item. 2. This item's goal does not need the change: undo your change (a "
            "deleted file: put it back). 3. Only when this item's goal cannot be met without it: "
            + cmd_line(task, "block", item_id, "--question", shlex.quote("item " + item_id + " needs <file>: <why>"))
            + " (for a deletion, or a step that cannot be undone, `block " + item_id + " --approval \"<step>\"`). "
            "And never revert a change you did not make: if one of these is not yours, reply `files changed that I did "
            "not change` and stop. Then " + cmd_line(task, "done", item_id))


def leave_for_owner(st, it, run, changed):
    """What this item's executor changed in the files of an item that has not started stays in the folder when
    the item is put aside. Recorded, so that it does not hold that item back as someone's uncommitted change
    (`hold_dirty`), and noted on that item, which commits it as part of its own work."""
    if run["worktree"]:  # a worktree goes when its run lands: such a change is saved in the run's outside patch
        return
    for p, h in changed.items():
        owner = next((o for o in st["items"] if o["id"] != it["id"] and o["status"] in ("pending", "blocked")
                      and covered(p, o["files"])), None)
        if owner and not untracked(h):
            st.setdefault("left", {})[p] = h
            note = f"The executor of item {it['id']} already changed {p}: check that change and keep what is right"
            if note not in owner["notes"]:
                owner["notes"].append(note)


# a step that a block may really need the user for; a block that only names files to change does not
DESTRUCTIVE = re.compile(r"\b(delet\w*|remov\w*|rm|drop\w*|eras\w*|purg\w*|wip\w*|overwrit\w*|irreversibl\w*|undone|"
                         r"push\w*|deploy\w*|publish\w*|send\w*|e-?mail\w*|contact\w*|migrat\w*|install\w*)\b", re.I)
ASKS_LEAVE = re.compile(r"\b(may|can|could|should|allowed|permission|approv\w*|ok|okay)\b", re.I)


def files_only(st, it, run, text, changed, question):
    """The files a `block` is about, when files are all it is about: it asks to change files that no other item
    owns and the plan does not protect. No user is needed for that (`done` adds them to the item), so the item
    is not put aside. [] for every other block."""
    if not it["files"] or DESTRUCTIVE.search(text) or (question and (not ASKS_LEAVE.search(text)
                                                                    or re.search(r"\bchecks?\b|\btests?\b", text, re.I))):
        return []
    named = [_norm_path(p).rstrip(".") for p in re.findall(r"(?<![\w/.-])((?:[\w.-]+/)+[\w.-]*|[\w-]+\.[A-Za-z]\w{1,4})(?![\w/-])", text)]
    named = [p for p in named if not p.startswith(("/", "../")) and ("/" not in p or p.endswith("/") or "." in p
                                                                    or os.path.lexists(os.path.join(run["dir"], p)))]
    outside = [p for p, h in changed.items() if not untracked(h)]
    about = [p for p in dict.fromkeys(named + outside) if not covered(p, it["files"])]
    if not about or sort_outside(st, it, run, about, changed)[2]:
        return []
    return about


def fail_try(task, item_id, command, code, log, run, mine):
    def go(st):
        it = items_by_id(st)[item_id]
        it["tries"] += 1
        it["check_failed"] = True  # from now on `plan` changes this check only on the user's answer
        what = "timed out" if code is None else f"exited {code}"
        if it["tries"] < TRIES:
            task.event("item_retried", item_id, {"reason": f"`{command}` {what}", "log": log})
            task.save(st)
            return None
        if keep_unverified(task, st, it, "check", f"its check `{command}` {what} on all {TRIES} tries; log {log}"):
            task.save(st)
            return it, "kept"
        kept = shelve(task, run, mine, f"{item_id}.patch")
        fail_item(task, st, it, f"`{command}` {what} on all {TRIES} tries; log {log}"
                  + (f"; its last diff {kept}" if kept else ""))
        task.save(st)
        return it, restored(kept)
    failed = locked(task, go)
    st = task.load()
    if failed is None:
        it = items_by_id(st)[item_id]
        raise Fail("check_failed", f"`{command}` {'timed out' if code is None else f'exited {code}'} "
                   f"(try {it['tries']} of {TRIES}). Log {log}, last lines:\n{tail(log)}", 1, "needs_fix",
                   f"fix the work, then {cmd_line(task, 'done', item_id)}. {WRONG_CHECK} Then: "
                   + cmd_line(task, "block", item_id, "--question", shlex.quote("the check `<cmd>` is wrong: <why>"))
                   + f" and go on to your next item. After try {TRIES} the item is put aside"
                   + (", its files go back to the last commit and its diff is saved" if st["git_top"] else
                      " with its attempt still in its files") + ": go on to your next item then too")
    if failed[1] == "kept":
        raise Fail("item_unverified", f"item {item_id}'s check still fails after {TRIES} tries. Nobody can reply "
                   "in this run, so its work is kept" + (f" (commit {failed[0]['commit']})" if failed[0]["commit"]
                                                         else "") + " and recorded as done but not verified; "
                   f"do not undo it and do not try again ({UNVERIFIED_DOC} says what is kept)", 1, "needs_fix",
                   next_in_run(task, st, failed[0]))
    raise Fail("item_failed", f"item {item_id} failed {TRIES} tries; its files are "
               + ("back as they were" if failed[1] else "left as they are, with its changes still in them"), 1,
               "needs_fix", next_in_run(task, st, failed[0]))


def landed_commit(run_dir, st, it):
    """The commit an earlier `done` made for this item, when the state write after it was lost."""
    return item_commits(run_dir, st).get(it["id"])


def keep_unverified(task, st, it, kind, why):
    """With nobody to reply, an item that asks the user, or whose check still fails on the last try, would lose
    its work to a patch that no one applies. Its work stays instead: the item's files are committed with the
    reason in the message, and the item is done with `unverified` set, so that items depending on it run and the
    summary says it is not verified. Returns False, and changes nothing, when that does not apply: someone can
    reply, the item is read-only or a fix item for the task check, or its files hold no change to keep."""
    if not unattended(st) or not it["files"] or it.get("origin") == "task_checks":
        return False
    run = next(r for r in st["runs"] if r["id"] == it["run"])
    top = git_top(run["dir"]) if st["git_top"] else None
    changed = changed_since(run["dir"], top, run["snapshot"]) if top else {}
    # what it changed outside its files and no other open item owns is its work too, and is kept with it
    outside = [p for p, h in changed.items() if not covered(p, it["files"]) and not untracked(h)]
    adopt, _, refuse = sort_outside(st, it, run, outside, changed)
    if top and not adopt and not any(covered(p, it["files"]) for p in changed):
        return False
    take_files(task, it, adopt) if adopt else None
    mine = [p for p in changed if covered(p, it["files"])]
    sha = commit_item(run["dir"], st, it, mine, f"NOT VERIFIED: {why}") if mine else None
    # What is refused to an item (a protected path, a deletion, a path outside the root) is not committed: nobody
    # agreed to it. It stays where it is, and later items of the run and `finish` do not take it for their own.
    # A change in the files of an item still to start stays for that item, and does not hold it back.
    # ponytail: a worktree is removed when its run lands, so there both go to the run's outside patch
    # (`outside_patches`), not to the main folder. Upgrade path: apply that patch on landing.
    leave_for_owner(st, it, run, {p: changed[p] for p in refuse})
    loose = {p: changed[p] for p in refuse if p not in st.get("left", {})}
    run["snapshot"].update(loose)
    beyond = {p: h for p, h in (outside_root(run, top) if top else {}).items() if not untracked(h)}
    run.get("snapshot_out", {}).update(beyond)
    it.update(status="done", commit=sha, block=None,
              unverified={"kind": kind, "why": why, "at": _now(),
                          "uncommitted": [] if run["worktree"] else sorted(loose) + sorted(beyond)})
    task.event("item_unverified", it["id"], {"kind": kind, "why": why, "commit": sha})
    return True


def commit_item(run_dir, st, it, paths, note=None):
    add_paths(run_dir, paths)
    msg = ["-m", it["title"], "-m", f"{it['goal'][:600]}", *(["-m", note] if note else []),
           "-m", f"AD-Item: {st['task_id']}/{it['id']}"]
    p = git(run_dir, "commit", "-q", *msg, "--", *lit(paths), check=False)
    if p.returncode != 0:
        raise Fail("commit_failed", f"git commit failed (a hook or the git identity): "
                   f"{(p.stderr or p.stdout).strip()[-800:]}", 1, "needs_fix",
                   "fix what the message names (a failing hook is part of the work), then run the same command again")
    return head(run_dir)


def finish_item(task, item_id, sha, result, untouched=(), found=None):
    def go(st):
        it = items_by_id(st)[item_id]
        it.update(status="done", commit=sha, block=None, untouched=list(untouched), shelved=None)
        if (found or "").strip():  # `next` starts nothing until `plan` has run after this (to_extend)
            it["found"] = " ".join(found.split())[:1000]
        it.pop("unverified", None)  # an earlier attempt that was kept unverified: this one passed its check
        if result:
            it["result"] = result
        task.event("item_done", item_id, {"commit": sha, "tries": it["tries"] + 1})
        task.save(st)
        return {"id": item_id, "status": "done", "commit": sha, "next": next_in_run(task, st, it)}
    return locked(task, go)


def next_in_run(task, st, it):
    run = next((r for r in st["runs"] if r["id"] == it.get("run")), None)
    if run is None:
        return "go on with your brief"
    by = items_by_id(st)
    left = [i for i in run["items"] if by[i]["status"] == "running"]
    if left:
        return f"next item: {left[0]} {by[left[0]]['title']}"
    nxt = cmd_line(task, "next")
    if run.get("self"):
        return f"every item in the brief is finished: run {nxt}"
    # the script cannot tell who runs `done`: an executor that was handed the brief, or the coordinator itself
    return ("every item in this brief is finished. If another agent gave you this brief, reply to it with one line "
            f"per item and stop. If you are the coordinator (you ran `start` or `next` in this session), run {nxt} "
            "now: until it runs, this work is not in the workspace and the task is not finished; a one-line reply "
            "is never your message to the user")


def cmd_block(task, a):
    if bool(a.question) == bool(a.approval):
        raise Fail("bad_input", "give exactly one of --question or --approval", 2)

    def go(st):
        it = items_by_id(st).get(a.id)
        if it is None or it["status"] != "running":
            raise Fail("not_running", f"item {a.id} is not running", 1)
        block = {"kind": "question" if a.question else "approval", "text": a.question or a.approval}
        run = next(r for r in st["runs"] if r["id"] == it["run"])
        top = git_top(run["dir"]) if st["git_top"] and it["files"] else None
        changed = changed_since(run["dir"], top, run["snapshot"]) if top else {}
        free = files_only(st, it, run, block["text"], changed, bool(a.question)) if top else []
        if free:  # only a question of which files the item may change: nothing is shelved, nobody is asked
            task.event("block_not_needed", a.id, {**block, "files": free})
            return {"id": a.id, "status": "running", "blocked": False, "files": free,
                    "next": f"no approval is needed for {names(free)}: a file that no other item owns and the plan "
                            "does not protect becomes the item's own when `done` runs, and is committed with it. "
                            f"Make the changes the goal needs, then {cmd_line(task, 'done', a.id)}"}
        # before anything is written: the commit can fail (a hook), and the item is then still running
        kept = keep_unverified(task, st, it, block["kind"], f"it asked the user and nobody could reply: {a.question}"
                               if a.question else f"its step has no approval: {a.approval}")
        if a.question:
            q = {"id": f"Q{len(st['questions']) + 1}", "type": "user_only", "text": a.question,
                 "default": a.default or "", "because": f"asked by item {a.id}", "asked": False, "answer": None,
                 "answer_source": None, "changed_at": None, "affected": [], "origin": "block"}
            st["questions"].append(q)
            it["needs"].append(q["id"])
            block["question"] = q["id"]
            # so that the plan file has the need too, and a later `plan` sees no edit in it
            add_question_to_plan_file(task, st, q, it["id"])
        if kept:
            task.save(st)
            return {"id": a.id, "status": "unverified", "commit": it["commit"], "why": it["unverified"]["why"],
                    "next": "nobody can reply in this run, so the item's work is kept and recorded as done but not "
                            f"verified; do not undo it ({UNVERIFIED_DOC} says what is kept). "
                            + next_in_run(task, st, it)}
        mine = [p for p in changed if covered(p, it["files"])]
        kept = shelve(task, run, mine, f"{a.id}-blocked.patch")
        it["shelved"] = os.path.join(task.dir, "patches", f"{a.id}-blocked.patch") if restored(kept) else None
        if kept:
            it["notes"].append(f"Work from before the block {kept}")
        leave_for_owner(st, it, run, {p: h for p, h in changed.items() if not covered(p, it["files"])})
        it.update(status="blocked", block=block)
        task.event("item_blocked", a.id, block)
        task.save(st)
        return {"id": a.id, "status": "blocked", "next": next_in_run(task, st, it)}
    return locked(task, go)


def cmd_decide(task, a):
    def go(st):
        rejected = []
        for r in a.reject:
            opt, sep, why = r.partition("::")
            if not sep or not opt.strip() or not why.strip():
                raise Fail("bad_input", f"--reject {r!r}: write \"<option>::<why it lost>\"", 2)
            rejected.append({"option": opt.strip(), "why": why.strip()})
        if not (a.criteria or a.because):
            raise Fail("bad_input", "give --criteria <Q-ids> or --because \"<evidence>\"", 2)
        d = {"id": f"D{len(st['decisions']) + 1}", "question": a.question, "chosen": a.chosen, "rejected": rejected,
             "criteria": _csv(a.criteria), "because": a.because, "supersedes": a.supersedes, "superseded_by": None}
        if a.supersedes:
            old = next((x for x in st["decisions"] if x["id"] == a.supersedes), None)
            if old is None:
                raise Fail("bad_input", f"no decision {a.supersedes}", 2)
            old["superseded_by"] = d["id"]
        st["decisions"].append(d)
        task.event("decided", d["id"], {"chosen": a.chosen})
        task.save(st)
        return {"id": d["id"], "next": "go on with what you were doing; the report lists this decision"}
    return locked(task, go)


def cmd_status(task, a):
    st = task.load()
    active = [r for r in st["runs"] if r["status"] == "active"]
    if st["status"] == "stopped":
        nxt = stop_action(task, st)["next"]
    elif st["status"] in ENDED:
        nxt = (cmd_line(task, "finish") + " prints the summary to report from; mark after the user replies. A new "
               "request from the user is not answered by this: do `new_request`")
    elif st["status"] == "handed_back":
        nxt = "none: the task was handed back"
    else:
        nxt = cmd_line(task, "next") + (" (once every executor of the active runs has replied; after a new session "
                                        "or compaction run it now: it restarts their unfinished items)"
                                        if active else "")
    return {"question": st["question"], "status": st["status"], "stop": st["stop"],
            "requirements": [f"R{i + 1}: {r}" for i, r in enumerate(st["requirements"])],
            "items": [{**{k: it.get(k) for k in ("id", "title", "status", "files", "tries", "commit", "result",
                                                 "block", "failure", "skill")}, "status": shown(it),
                       **({"also_changed": it["also_changed"]} if it.get("also_changed") else {}),
                       **({"unverified": it["unverified"]} if shown(it) == "unverified" else {})}
                      for it in st["items"]],
            "answers": [{**qview(q), "answer": q["answer"], "source": q["answer_source"], "affected": q["affected"]}
                        for q in st["questions"]],
            "decisions": st["decisions"], "active_runs": [{"run": r["id"], "items": r["items"], "brief": r["brief"]}
                                                          for r in active],
            "plan": task.plan_path,
            **({"new_request": NEW_REQUEST.format(plan=task.plan_path, cmd=cmd_line(
                task, "plan", "--request-file", "<file with the new request, verbatim>"), nxt=cmd_line(task, "next"),
                state="has ended" if st["status"] in ENDED else f"is {st['status']}")}
               if st["status"] != "handed_back" else {}),
            "next": nxt}


# what `status` says about a message the task's requirements do not cover: the saved task answers the old request
NEW_REQUEST = ("This task {state}; what it finished and what is open is listed above, and `next` continues it. A "
               "message from the user that asks for something its requirements do not cover is new work: never "
               "answer it with \"complete\" or the task's status, never redo the finished items and never do it outside this "
               "method. Plan it: add its requirements and items to {plan} (keep what is there), write the message "
               "into a file, run {cmd}, then {nxt}. That also reopens a task that has ended or stopped; what a stop "
               "waited for stops the task again once the new items are finished. Only a separate job, which none of "
               "these requirements or files has to do with, is a new plan file and start with `--separate`. Either way "
               "the briefs name what is already finished.")


def cmd_resume(task, a):
    def go(st):
        if st["status"] == "handed_back":
            return {"status": "handed_back", "next": "none: stop using this method on this task"}
        refuse_complete(task, st)
        by = items_by_id(st)
        for ids, ok in ((_csv(a.approve), True), (_csv(a.deny), False)):
            for i in ids:
                it = by.get(i)
                if it is None or it["status"] != "blocked" or it["block"]["kind"] != "approval":
                    raise Fail("bad_input", f"item {i} is not waiting for an approval", 2)
                text = it["block"]["text"]
                it["notes"].append(f"The user approved: {text}" if ok else
                                   f"The user refused: {text}. Reach the goal without it.")
                it.update(status="pending", block=None)
                task.event("approval", i, {"approved": ok, "step": text})
        for i in _csv(a.keep):
            keep_shelved(task, st, by.get(i), i)
        was = st["stop"]
        st["status"], st["stop"] = "active", None
        task.event("resumed", None, {"stop": was, "new_session": a.new_session})
        task.save(st)
        # `next` starts the item again as it is, and `plan` does not edit a running item: so an answer that
        # changes the item (a wrong check command) has to reach the plan before `next`
        asked = {q["id"] for q in st["questions"] if q.get("origin") == "block" and q["answer"] is not None}
        waits = [it["id"] for it in st["items"] if it["status"] == "pending" and asked & set(it["needs"])]
        return {"status": "active", "was": was, "next": (
            f"if the user's answer itself says to change item {', '.join(waits)} (a wrong `check_cmd`, another "
            f"goal), first edit {task.plan_path} and run {cmd_line(task, 'plan')}; if it says to leave a check "
            "failing, do not change the check: give the item `\"status\": \"failed\"` and `\"failure\": \"<the "
            "user's words>\"` there and run the same command. An answer that decides nothing (\"no preference\", "
            "\"use your judgement\") allows neither a changed check nor code changed to make a check pass. "
            "Then " if waits else "") + cmd_line(task, "next")}
    return locked(task, go)


def keep_shelved(task, st, it, item_id):
    """The user said to keep the work of an item that was put aside on a question or an approval, without settling
    it: the shelved diff is put back and committed, and the item is done but not verified, as in a run with
    nobody to reply. Items that depend on it then run."""
    patch = it.get("shelved") if it else None
    if not patch or it["status"] not in ("blocked", "pending") or not os.path.isfile(patch):
        raise Fail("bad_input", f"item {item_id} has no shelved work to keep (only an item put aside by `block` "
                   "with changes in its files has)", 2)
    top = st["git_top"]
    if git(top, "apply", "--whitespace=nowarn", patch, check=False).returncode != 0 \
            and git(top, "apply", "--reverse", "--check", patch, check=False).returncode != 0:  # not there already
        raise Fail("keep_failed", f"the work shelved for item {item_id} no longer fits the files as they are now",
                   1, "needs_fix", f"resume without --keep for item {item_id}: its next executor redoes the work, "
                   f"with {patch} to read")
    asked = [q["text"] for q in st["questions"] if q["id"] in it["needs"] and q.get("origin") == "block"]
    block = it["block"] or {"kind": "question", "text": asked[-1] if asked else ""}
    why = f"the user said to keep it as it is; not settled: {block['text']}"
    mine = [p for p in dirty_files(top, st["root"]) if covered(p, it["files"])]
    sha = commit_item(st["root"], st, it, mine, f"NOT VERIFIED: {why}") if mine else None
    it.update(status="done", commit=sha, block=None, shelved=None,
              unverified={"kind": block["kind"], "why": why, "at": _now(), "uncommitted": []})
    task.event("item_unverified", it["id"], {"kind": block["kind"], "why": why, "commit": sha, "by": "user"})


def cmd_doctor(a):
    root = os.path.realpath(a.root)
    if not os.path.isdir(root):
        raise Fail("bad_input", f"no folder {root}", 2)
    top = git_top(root)
    value, layer, problems = resolve_max_parallel(a.max_parallel, {}, root, top)  # what a start here would get
    return {"max_parallel": value, "layer": layer,
            "layers": {"default": MAX_PARALLEL, "env": os.environ.get(ENV_MAX_PARALLEL),
                       "user_config": user_config_path(),
                       "project_config": os.path.join(top or root, PROJECT_CONFIG)},
            "git": {"root": root, "top": top, "worktrees": top is not None}, "cpus": os.cpu_count(),
            "problems": problems,
            "next": f"start refuses here until the {layer} setting is fixed or removed" if value is None else
                    "start --max-parallel N sets the task value; ad tune --max-parallel N --task <dir> "
                    "changes it for the next round"}


def refuse_complete(task, st):
    if st["status"] in ENDED:
        raise Fail("task_complete", "the task is complete; `mark --mark reworked` reopens it", 1, "needs_fix",
                   f"{cmd_line(task, 'finish')} prints the summary again; only the user's rework reopens the task")


def cmd_stop(task, a):
    def go(st):
        refuse_complete(task, st)
        do_stop(task, st, a.condition, a.detail)
        return {"status": "stopped", "next": "tell the user why; continue only after their reply, with resume"}
    return locked(task, go)


def cmd_finish(task, a):
    return locked(task, lambda st: finish_now(task, st))


def finish_now(task, st):
    if st["status"] == "stopped":
        raise Fail("task_stopped", f"the task is stopped ({st['stop']['condition']})", 1, "needs_user",
                   stop_action(task, st)["next"])
    if st["status"] in ENDED:
        return summary(task, st)
    busy = [it["id"] for it in st["items"] if it["status"] in ("pending", "running", "blocked")]
    if busy or any(r["status"] == "active" for r in st["runs"]):
        raise Fail("not_finished", f"items {', '.join(busy) or 'in active runs'} are not finished", 1,
                   "needs_fix", cmd_line(task, "next"))
    if review_due(st):
        raise Fail("review_needed", "the work needs its review first", 1, "needs_fix", cmd_line(task, "next"))
    if st["git_top"]:
        now, before = dirty_files(st["git_top"], st["root"]), st.get("start_dirty", {})
        loose = {p for it in unverified_items(st) for p in it["unverified"].get("uncommitted", [])}
        left = sorted(p for p, h in now.items() if before.get(p) != h and not untracked(h) and p not in loose)
        if "start_dirty_out" in st:  # the rest of the repository, when the root is below its top (`../` names)
            now.update(dirty_files(st["git_top"], st["root"], outside=True))
            before = {**before, **st["start_dirty_out"]}
        st["untracked_left"] = sorted(p for p, h in now.items() if before.get(p) != h and untracked(h))[:50]
        if left:
            raise Fail("uncommitted_changes", f"files changed during the task are not committed: "
                       f"{names(left)}", 1, "needs_user",
                       "ask the user to commit, stash or undo them (never undo a change you did not make), then "
                       + cmd_line(task, "finish"))
    failed = task_checks(task, st, "finish") if any(it["status"] == "done" and it["files"]
                                                    for it in st["items"]) else None
    kept = unverified_items(st)
    if failed and unattended(st) and kept:  # nobody can settle it: the task ends unverified, with `task_check`
        st["check_failed"] = True
    elif failed:
        command, code, log = failed
        st["check_failed"] = True
        gave_up = [f"item {it['id']} failed: {it['failure']}" for it in st["items"] if it["status"] == "failed"]
        if gave_up:  # a fix item would redo what already failed, or what the user said to leave
            return do_stop(task, st, "task_checks_failed", f"task check `{command}` exits {code}; "
                           + "; ".join(gave_up) + f"; log {log}")
        task.save(st)
        raise Fail("checks_failed", f"task check `{command}` exits {code}; log {log}:\n{tail(log, 15)}", 1,
                   "needs_fix", f"add a fix item to {task.plan_path}, run plan, then next")
    if st["git_top"]:
        for r in st["runs"]:
            if r.get("worktree") and os.path.isdir(r["worktree"]):
                # lint: no-dry-run: a worktree this task made; every run is closed here, so its work has landed
                git(st["git_top"], "worktree", "remove", "--force", r["worktree"], check=False)
                # lint: no-dry-run: that worktree's own branch, which this task made
                git(st["git_top"], "branch", "-D", r["branch"], check=False)
    st["status"] = "unverified" if kept else "complete"
    st["finished_at"] = _now()
    task.event("stopped", None, {"condition": st["status"]})
    task.save(st)
    return summary(task, st)


def summary(task, st):
    rec = task.record()
    items = [it for it in st["items"] if it["status"] != "dropped"]
    tokens = [l["data"] for l in rec if l["event"] == "tokens"]
    end = st.get("finished_at") or _now()
    unconfirmed = [{**qview(q), "answer": q["answer"], **({"guess": True} if q.get("guess") else {})}
                   for q in st["questions"] if q["answer_source"] == "default_unconfirmed"]
    unverified, check = unverified_view(st), st.get("task_check")
    return {"question": st["question"], "status": st["status"],
            **({"unverified": unverified} if unverified else {}),
            **({"task_check": {**check, "output": tail(check["log"], 15)}} if unverified and check else {}),
            "items": [{**{k: it[k] for k in ("id", "title", "status", "commit", "result", "skill")},
                       "status": shown(it), **({"also_changed": it["also_changed"]} if it.get("also_changed") else {})}
                      for it in items],
            "failed": [{"id": it["id"], "title": it["title"], "why": it["failure"]}
                       for it in items if it["status"] == "failed"],
            "decisions": st["decisions"],
            "unconfirmed_defaults": unconfirmed,
            "checks_changed": st.get("checks_changed", []),  # after the check failed, on the user's answer
            "changed_answers": [{"id": q["id"], "affected": q["affected"]} for q in st["questions"] if q["changed_at"]],
            "review": os.path.join(task.dir, "review.md") if st["review_state"] == "done" else None,
            "review_state": st["review_state"],  # `missing`: a review was due and its executor wrote none
            "untracked_left": st.get("untracked_left", []),
            "outside_patches": [r["outside"] for r in st["runs"] if r.get("outside")],
            "kept_files": [k for r in st["runs"] for k in r.get("kept_files", [])],
            "branches_left": [r["branch"] for r in st["runs"] if r.get("branch_kept")],
            "max_parallel": st["max_parallel"],
            "cost": {"wall_s": round((_ts(end) - _ts(st["started_at"])).total_seconds()),
                     "runs": len([r for r in st["runs"] if r["kind"] == "work"]),
                     "parallel_runs": len([r for r in st["runs"] if r.get("worktree")]),
                     "tries": sum(it["tries"] + (it["status"] == "done"
                                                 and (it.get("unverified") or {}).get("kind") != "check")
                                  for it in items),
                     "done": sum(shown(it) == "done" for it in items),
                     "unverified": len(unverified),
                     "failed": sum(it["status"] == "failed" for it in items),
                     "tokens": tokens[-1] if tokens else None},
            "action": "report",
            "next": (f"the task is NOT complete: {len(unverified)} item(s) are done but not verified. "
                     if unverified else "")
                    + f"read {REPORT_DOC} and write the report it describes (answer first); "
                    + (UNVERIFIED_SAY + (" Say with it that the task check FAILED (`task_check`: its command, "
                                         "`kind` and `output`)." if check else "") + " Then, "
                       if unverified else "")
                    + f"after the user replies, {cmd_line(task, 'mark', '--mark', '<accepted|reworked|unmarked>')}"
                    + ("; the report must say that nobody confirmed the `unconfirmed_defaults` (one with `guess` "
                       "is a value you chose yourself: say that the user never gave it)" if unconfirmed else "")
                    + ("; the report names the `also_changed` files of each item that has them"
                       if any(it.get("also_changed") for it in items) else "")
                    + ("; the report must name each check in `checks_changed`: what it was, what it is now and "
                       "the user's answer that allowed it" if st.get("checks_changed") else "")}


def cmd_mark(task, a):
    def go(st):
        if st["status"] not in ENDED:
            raise Fail("not_complete", "mark a task after finish", 1, "needs_fix", cmd_line(task, "finish"))
        if a.mark == "reworked" and not a.reason:
            raise Fail("bad_input", "a reworked mark needs --reason", 2)
        st["mark"] = {"mark": a.mark, "reason": a.reason}
        if a.mark == "reworked":
            st["status"], st["review_state"] = "active", "none"
        task.event("marked", None, {"mark": a.mark, "reason": a.reason})
        task.save(st)
        return {"mark": a.mark, "next": (f"edit {task.plan_path} for the rework, run plan, then next"
                                         if a.mark == "reworked" else "nothing more")}
    return locked(task, go)


def cmd_log(task, a):
    def go(st):
        data = json.loads(a.data) if a.data else {}
        if not isinstance(data, dict):
            raise Fail("bad_input", "--data must be a JSON object, such as '{\"input\": 1200}'", 2)
        if a.event == "wrong_engagement":
            st["status"] = "handed_back"
        task.event(a.event, a.ref, data)
        task.save(st)
        if a.event == "wrong_engagement":
            left = left_behind(st)
            return {"logged": a.event, **({"worktrees_left": left} if left else {}),
                    "next": (handed_back_next(left) or "") + "carry on as normal work, without this method"}
        return {"logged": a.event, "next": cmd_line(task, "status")}
    try:
        return locked(task, go)
    except ValueError as e:
        raise Fail("bad_input", f"--data is not JSON: {e}", 2)
