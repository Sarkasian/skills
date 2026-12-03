#!/usr/bin/env python3
"""Run a skill's trigger evals and task evals in a headless agent CLI. Standard library only.

Built and checked against the Cursor CLI (`cursor-agent`). Each run gets a fresh temporary folder outside this
repository, with a workspace in it. What else the agent can reach is set by --confine:

  namespace  (Linux) The agent runs in a mount namespace of its own (`unshare --user --map-root-user --mount`),
             in which these folders are each replaced by an empty one: the user's home folder, the system temp
             folder, the skill's repository (the git work tree of --skill and, for a linked work tree, the main
             one; the skill's parent folder when it is in no repository), the evals folder and, for task,
             --out-dir. What stays: the run's own folder, at its own path, with the workspace and a home folder
             that `~` and HOME point at, and the --keep paths. So the agent cannot read the user's skills, MCP
             settings and files, the skill under test, the evals or another run. Inside, the agent is user 0
             (`id -u`); the files it writes belong to the user who started the evals. What it writes in the temp
             folder is gone when the run ends.
             Not hidden: every other folder (`/etc`, `/usr`, `/var/tmp`, `/mnt`, other drives) and the network.
             It keeps a run from finding the other files. It has not been examined as a security boundary
             against a program that sets out to leave it (one way was tried and is refused by the kernel:
             `/proc/<pid>/root` of a process outside).
  home       No namespace. HOME points at a fresh folder in the run's folder, with a link to each --keep path
             that lies under the real home. This only redirects `~`: the user's skills, settings and MCP servers
             are not found there, and every absolute path still works, the real home folder included.
  none       The agent runs as the user, with the user's home.
  auto       (default) namespace where a probe shows it can be had, else home, else (a system that lets this
             user make no link to a folder) none. A fall-back is named in a NOTE line on stderr. Asking for
             namespace or home by name where it cannot be had is exit 2.

  --keep PATH (repeatable) names a file or folder the confined agent still needs. Under the home folder it is
  shown at the same place under the run's home (namespace: mounted; home: a link to the folder itself, so a file
  the CLI rewrites there lands in the real folder). Under another hidden folder it is shown where it is
  (namespace). The folder the agent command is installed in is always kept: the command is looked up on PATH
  and resolved, and the folder is the one above `versions/` when its path has one, else the folder of the file;
  a command whose files lie wider needs a --keep. With no --keep and the Cursor CLI as the agent, the CLI's
  login folder `~/.config/cursor` is kept; a --keep replaces that default. Other words of --agent-cmd are not
  looked at: a script named there has to lie outside the hidden folders or be kept.
  A confined agent has none of the user's installed skills and plugins, so results depend less on the machine.
  Whether the CLI puts its own built-in skills into a fresh home has not been checked.
  Windows: namespace cannot be had. home also sets USERPROFILE and needs the right to make a symbolic link
  (Developer Mode, or an administrator); without it auto takes none. A run that is stopped is ended with
  `taskkill /T`, which does not find a process whose parent has already ended. Setup commands run in cmd.exe.
  A path in a command is also found when it starts with a drive letter or %USERPROFILE%, or is parted by backslashes.

  trigger  Runs every query in trigger_evals.json N times (--runs, default 3) in read-only mode. A run counts as
           triggered when the agent starts a tool call that names `<name>/SKILL.md`; the run is stopped at that
           point, or after --max-tool-calls tool calls without one (default 8), or at the agent's answer.
           Confined (namespace, home), the skill is installed in each run's own home, at
           `<run>/home/.agents/skills/<name>/`, and the user's home is not touched; the skill then competes
           with no other installed skill of the user. With --confine none it is installed for the user, at
           ~/.agents/skills/<name>/, for the length of the command and removed at the end, and the command
           refuses to start if that folder already exists. The workspace holds a two-file
           stand-in project and no skill. (A skill inside the workspace is read as part of "this repo" by any
           question about the repo, which is not a trigger.) Appends one line per run to --out:
           {"query", "should_trigger", "triggered", "first_skill", "seconds", "model"}.
  task     Runs evals.json cases to completion, without the skill and with it (copied to
           `.agents/skills/<name>/` in the workspace), with writes allowed, --runs times each arm (default 1).
           It does not grade: read each workspace against the case's expectations.
           Order: every baseline ("without") run first, of every case and every repeat, then every "with" run,
           so no copy of the skill made by this command exists while a baseline runs, and the two arms of a
           case never run at the same time. --parallel applies inside each of the two phases.
           Place: each run works in its own temporary folder (`skill-eval-run-*` under the system temp folder),
           not under --out-dir. When the run ends, its workspace, its transcript and (confined) what it left
           in its home folder are moved to --out-dir/<id>-<arm>/, or --out-dir/<id>-<arm>-r<n>/ when --runs is
           over 1, and the temporary folder is removed. Paths inside the transcript are the temporary ones,
           also under --confine namespace, where the run's folder is shown at its own path; the summary gives
           both (`run_workspace`, `workspace`).
           Setup: a case's `setup`, when it is a list of shell commands, is run in the workspace before the
           agent starts, each with --setup-timeout seconds (default 120). The commands are the eval author's:
           they run as the user, with the user's home, outside the confinement. A command that fails or times
           out fails that run with an error and the agent is not started. A `setup` that is text is a note for
           the person running the evals: it is printed and not run, and every run of that case gets
           `setup_note_not_applied`: true in its summary row, since the runner cannot tell whether it was done.
           Replies: a case may need the user's answers. A case with `scripted_answers` (a list of {"fact",
           "answer"}), a `fallback_reply` or `follow_ups` (a list of {"after", "text"}) is answered by the runner,
           up to --max-replies times (default 3), unless it has `"unattended": true`. When the agent ends a turn:
             1. Hook. `open_questions(workspace)` of the hook file (--reply-hook, default `reply_hook.py` beside
                the evals folder, when there is one) reads the state the skill under test keeps in the workspace
                and returns what the agent waits on the user for (the questions asked and not yet answered, a
                stop that waits for the user), as [{"id", "text"}], so a reply goes out also when the agent's
                last message has no question mark. Each gets the
                scripted answer whose `fact` shares at least half its words, and at least two (one when the
                fact has one), with the question's text (the best match first, each answer once), else the
                entry's own "fallback" when the hook gives one (source `hook`), else the case's
                fallback reply. Short and filler words are not counted, a word counts as shared in another
                form too (list, listed), and an identifier counts as its parts too (`late_fee_cap`: late, fee,
                cap). No model is used. The hook is the eval author's code and runs in this
                process, as the user.
             2. Second model. When the hook gives none (no hook, or no state, as in a baseline), --user-model
                is given and the agent's last message has a question mark, one call of the agent command
                with `--mode ask --model <user model>` gets that message, the scripted answers and the fallback
                reply, with the order to answer only what was asked, only from those, and to say NO_QUESTION
                when nothing was asked. It runs in a run folder of its own with an empty workspace, confined
                as the agent is. Its answer is the reply; NO_QUESTION means the agent does not wait.
             3. Follow-ups. One with "after": "round" is added to the first reply that answers questions. The
                others are sent one at a time when the agent has ended a turn and no question is open;
                "after": "new_session" starts a new chat in the same workspace, any other value goes on in
                the same chat. Their order: the hook file may also have `due(workspace)`, which returns
                {after value: true or false} for the `after` values whose moment the skill's state shows
                (for example {"result": true} while a finished result waits for the user's verdict). A
                follow-up whose value is true goes first, also before the second model is asked. One whose
                value is false is held back while another can go, and is sent last with the source
                `follow_up_not_due`. Values the hook does not name, and every value without `due`, go in
                the order of the list.
           With no reply to give, the run ends. A reply is sent with the --resume-args words added to the agent
           command (default `--resume {session_id}`; the id is taken from the `session_id` of the agent's
           events, and a run with none is an error once a reply is due). The prompt of a case that is not
           answered (no such field, unattended, or --max-replies 0) gets a note that the run is non-interactive;
           an answered case gets none. --timeout is for each turn and --run-timeout for the run with all its
           turns (default: --timeout times the turns the run may have).
           The transcript holds every turn, with a line {"type": "eval_reply", "reply", "sources", "new_session",
           "text"} before each reply and {"type": "eval_user_model", "said", "usage"} after each call of the
           second model. Sources are `scripted`, `hook`, `fallback` (one per question), `user_model`, `follow_up` and
           `follow_up_not_due`.
           result.md then holds the last message of every turn and each reply. The summary row gets `replies`
           ({"count", "sources": one list per reply}), `replies_capped` (true when the agent still waited or a
           follow-up was left at the cap), `usage` (the agent's turns added up) and `user_model` ({"calls",
           "usage"}), the second model's, counted apart.
           Summary (stdout and --out-dir/summary.json), per run: `run` (1 to --runs), `confinement` (namespace,
           home or none), `home` (confined: where the run's home folder was moved to), `first_skill` and
           `skills_loaded` (every `<name>/SKILL.md` the agent named in a tool call, in order), `outside_paths`
           (paths outside the workspace named in its tool calls; `~` is read as the run's home when confined)
           and, for a baseline, `baseline_contaminated` with
           `contamination_reason` when it named the skill under test (a folder of that name anywhere on disk),
           the evals folder, --out-dir or another run's temporary folder. Each contaminated baseline also gets
           a WARNING line on stderr, and so does, with --confine none, a copy of the skill installed at
           ~/.agents/skills/<name>/.
           Limits of that scan: it reads the arguments of the tool calls in the transcript, not what the
           tools did. A path counts when it is the value of a path argument, or is written out in a shell
           command (absolute, `~/`, `$HOME/` or `../`). A path built by the shell (a variable, a glob, `cd`
           then a relative name), a recursive search started from a parent folder, and anything a script
           the agent runs opens by itself are not seen; text in a shell command that only looks like a path
           is listed. The host's tool-output cache for the run's own workspace counts as inside. A host's
           built-in skills are listed in `skills_loaded` and do not set the flag. Under --confine namespace
           a named path that is hidden was not read, and the flag is still set for it: the agent went looking.
           With home or none a clean flag is not proof of a clean baseline: read `outside_paths` and the
           transcript before trusting one.

Usage:
  python3 dev/authoring-agent-skills/run_evals.py trigger --skill skills/<name> --out runs.jsonl [--runs 3]
  python3 dev/authoring-agent-skills/run_evals.py task --skill skills/<name> --out-dir DIR [--ids 1,3] [--runs 1]
Common flags: --evals-dir DIR (default dev/<name>/evals), --parallel N (default 4), --timeout SECONDS,
  --model NAME, --agent-cmd "..." (default "cursor-agent"), --confine auto|namespace|home|none, --keep PATH,
  task only: --arm both|without|with, --max-replies N, --reply-hook FILE, --user-model NAME, --resume-args "...", --run-timeout SECONDS,
  --dry-run (print the planned runs in their order, the agent command, the confinement with the hidden folders
  and the kept paths and, for task, the setup commands and notes and what is set for replies; it makes the namespace probe, starts no agent
  and writes nothing).
Runs that fail or time out are written to stderr and to <out>.errors.jsonl, never counted as "not triggered".
Exit codes: 0 all runs finished, 1 some runs failed (a failed setup command included), 2 bad input or a
confinement asked for by name that cannot be had.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# A headless run has nobody to answer questions, so every task prompt gets this suffix, with and without the skill.
NON_INTERACTIVE = ("\n\nThis is a non-interactive run: do not ask me questions. State the assumptions you make "
                   "and carry on to the end.")
SKILL_READ = re.compile(r"/([^/\"\\]+)/SKILL\.md")
SKILL_NAMED = re.compile(r"/([^/\"\\]+)/SKILL\.md(?![\w.])")  # not SKILL.md.tmpl
RUN_PREFIX = "skill-eval-run-"  # each task run's temporary folder; a baseline that names another one is contaminated
# Tool-call arguments whose whole value is a path, and those that hold text to write or to search for (not scanned).
PATH_KEYS = {"path", "targetDirectory", "workingDirectory", "target_directory", "working_directory", "file_path", "cwd"}
TEXT_KEYS = {"streamContent", "content", "contents", "oldString", "newString", "old_string", "new_string", "todos",
             "prompt", "query", "pattern", "glob", "globPattern", "searchTerm", "url", "description"}
# A path written out in a command: absolute, under the home folder, or climbing out with ../ . Not part of a URL or a word.
PATH_IN_TEXT = re.compile(r"""(?<![\w/:.~$\\-])(?:(?:~|\$HOME|\$\{HOME\})?/|\.\./)[^\s"'`;|&<>()\[\]{},*?=:\\]*""")
HOME_WORD = re.compile(r"^(~|\$HOME|\$\{HOME\})(?=/|$)")
if os.name == "nt":  # there a path may also start with a drive or %USERPROFILE%, and \ parts it as / does
    PATH_IN_TEXT = re.compile(r"""(?<![\w/:.~$%\\-])(?:[A-Za-z]:[\\/]|(?:~|\$HOME|\$\{HOME\}|%USERPROFILE%)?[\\/]|\.\.[\\/])[^\s"'`;|&<>()\[\]{},*?=:]*""")
    HOME_WORD = re.compile(r"^(~|\$HOME|\$\{HOME\}|%USERPROFILE%)(?=[\\/]|$)")


def flat(tool_call: object) -> str:
    """A tool call as one JSON text to search for .../<skill>/SKILL.md; on Windows with / for each \\ of a path."""
    text = json.dumps(tool_call)
    return text.replace("\\\\", "/") if os.name == "nt" else text


def slug(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", path).strip("-")


def scan_transcript(transcript: Path, ws: Path, home: Path | None = None) -> tuple[list[str], list[str]]:
    """(skills loaded, paths outside the workspace) named in the tool calls of a stream-json transcript. `home` is what `~` was for the agent."""
    ws_s, home = str(ws), str(home or Path.home())
    own, parent = slug(ws_s), slug(str(ws.parent))
    root = os.path.normpath(os.path.join(ws_s, "/"))  # "/"; on Windows the top of the workspace's drive
    skills: list[str] = []
    found: set[str] = set()

    def add(raw: str, whole: bool) -> None:
        for m in ([raw] if whole else PATH_IN_TEXT.findall(raw)):
            m = HOME_WORD.sub(lambda _: home, m)
            if not whole and (m.startswith("//") or "^" in m or "$" in m):  # a pattern or a comment, not a path
                continue
            p = os.path.normpath(os.path.join(ws_s, m))
            if p == root or p.startswith(os.path.join(root, "dev") + os.sep) or p == ws_s or p.startswith(ws_s + os.sep):
                continue
            # the host keeps tool output for a workspace in a folder named after the workspace path, sometimes cut
            # short with a hash; that folder is the run's own. The cut name must still hold the run's unique folder.
            if any(slug(c) == own or (re.fullmatch(r".+-[0-9a-f]{7}", c) and own.startswith(slug(c[:-8])) and slug(c[:-8]).startswith(parent))
                   for c in Path(p).parts):
                continue
            found.add(p)

    def walk(node: object, key: str = "") -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k not in TEXT_KEYS:
                    walk(v, k)
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, str) and node:
            add(node, key in PATH_KEYS)

    calls, failed = [], set()
    with transcript.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(e, dict) or e.get("type") != "tool_call" or not isinstance(e.get("tool_call"), dict):
                continue
            call = e["tool_call"]
            if e.get("subtype") == "started":
                calls.append(call)
            elif e.get("subtype") == "completed" and call.get("toolCallId") and any(
                    isinstance(v, dict) and isinstance(v.get("result"), dict) and "error" in v["result"] for v in call.values()):
                failed.add(call["toolCallId"])  # a read that failed loaded nothing
    for call in calls:
        if call.get("toolCallId") not in failed:
            for name in SKILL_NAMED.findall(flat(call)):
                if name not in skills:
                    skills.append(name)
        walk(call)
    return skills, sorted(found)


def contamination(paths: list[str], skill: Path, evals_dir: Path, out_dir: Path, run_parent: Path) -> str:
    """Why a baseline cannot be trusted, or "". One example path per reason."""
    def under(p: str, d: Path) -> bool:
        return p == str(d) or p.startswith(str(d) + os.sep)

    reasons: dict[str, str] = {}
    for p in paths:
        if under(p, run_parent):
            continue  # the run's own temporary folder, which holds its transcript
        if under(p, evals_dir):
            reasons.setdefault("the evals folder", p)
        elif skill.name in Path(p).parts:  # the source, an installed copy, or the copy in another run's workspace
            reasons.setdefault("the skill under test", p)
        if under(p, out_dir) or any(c.startswith(RUN_PREFIX) for c in Path(p).parts):
            reasons.setdefault("another run's folder", p)
    return "; ".join(f"{why}: {p}" for why, p in reasons.items())


def is_under(p: Path | str, d: Path | str) -> bool:
    p, d = str(p), str(d).rstrip(os.sep)
    return p == d or p.startswith(d + os.sep)


NAMESPACE = ["--user", "--map-root-user", "--mount"]  # flags of `unshare`: a private mount table, as root inside it


def probe_namespace() -> str:
    """"" when this machine lets a user make a mount namespace and mount a tmpfs in it, else the reason."""
    exe = shutil.which("unshare")
    if not exe:
        return "there is no `unshare` command"
    try:
        p = subprocess.run([exe, *NAMESPACE, "sh", "-c", 'mount -t tmpfs tmpfs "$1"', "sh", tempfile.gettempdir()],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    return "" if p.returncode == 0 else (p.stderr.strip().splitlines() or [f"unshare ended with exit {p.returncode}"])[-1]


def can_link() -> bool:
    with tempfile.TemporaryDirectory() as d:
        try:
            os.symlink(d, Path(d) / "link", target_is_directory=True)
        except (OSError, NotImplementedError):
            return False
    return True


def repo_roots(skill: Path) -> list[Path]:
    """The folders that hold a copy of the skill's repository: its work tree and, for a linked work tree, the main one."""
    try:
        p = subprocess.run(["git", "-C", str(skill), "rev-parse", "--show-toplevel", "--git-common-dir"], capture_output=True, text=True, timeout=30)
        lines = p.stdout.splitlines() if p.returncode == 0 else []
    except (OSError, subprocess.TimeoutExpired):
        lines = []
    if len(lines) != 2:
        return [skill.parent]
    common = (skill / lines[1]).resolve()
    return [Path(lines[0]).resolve(), common.parent if common.name == ".git" else common]


def plan_confinement(want: str, cmd: list[str], keep: list[Path], hide: list[Path]) -> tuple[dict | None, str]:
    """(the plan for --confine, a note for stderr) or (None, why it cannot be had)."""
    home, note = Path.home().resolve(), ""
    mode = want
    if want in ("auto", "namespace"):
        why = probe_namespace()
        if why and want == "namespace":
            return None, f"--confine namespace cannot be had on this machine: {why}"
        mode = "home" if why else "namespace"
        note = f"NOTE: --confine auto chose home, because a mount namespace cannot be had here: {why}" if why else ""
    if mode == "home" and not can_link():
        if want == "home":
            return None, "--confine home cannot be had on this machine: it does not let this user make a link to a folder"
        mode, note = "none", note + "\nNOTE: --confine auto chose none, because this user may not make a link to a folder"
    if mode == "none":
        return {"mode": "none"}, note.strip()
    exe = shutil.which(cmd[0])
    if not exe:
        return None, f"the agent command {cmd[0]!r} was not found on PATH"
    exe = Path(exe).resolve()
    # the folder the command is installed in: the one above `versions/` when it has one, else the folder of the file
    install = Path(*exe.parts[:exe.parts.index("versions")]) if "versions" in exe.parts[:-1] else exe.parent
    missing = [str(k) for k in keep if not k.exists()]
    if missing:
        return None, f"--keep: no such path: {', '.join(missing)}"
    if not keep and exe.stem == "cursor-agent" and (home / ".config" / "cursor").is_dir():
        keep = [home / ".config" / "cursor"]  # where the Cursor CLI keeps its login
    keep = [k.resolve() for k in keep] + [install]
    roots = sorted({h.resolve() for h in [home, Path(tempfile.gettempdir()), *hide]})
    roots = [r for r in roots if not any(r != o and is_under(r, o) for o in roots)]
    if mode == "namespace" and Path(roots[0].anchor) in roots:
        return None, "--confine namespace cannot hide the root folder; move the skill, the evals folder or --out-dir out of it"
    if not is_under(exe, home):
        inside = exe
    else:  # under the real home, which the namespace hides: the command is started from its place under the run's home
        inside = Path("{home}") / exe.relative_to(home)
    return {"mode": mode, "home": home, "roots": roots, "keep": [k for n, k in enumerate(keep) if k not in keep[:n]],
            "cmd": [str(inside) if mode == "namespace" else cmd[0], *cmd[1:]]}, note


def confine(plan: dict, run: Path, ws: Path, cmd: list[str]) -> tuple[list[str], dict]:
    """The command and the environment that start `cmd` for the run in folder `run`, under the plan. Makes <run>/home."""
    env = dict(os.environ)
    if plan["mode"] == "none":
        return cmd, env
    home, fake = plan["home"], run / "home"
    fake.mkdir(exist_ok=True)
    env["HOME"] = str(fake)
    if os.name == "nt":
        env["USERPROFILE"] = str(fake)
    for name in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
        env.pop(name, None)  # they would point back into the real home
    in_home = [(k, fake / k.relative_to(home)) for k in plan["keep"] if is_under(k, home) and k != home]
    cmd = [cmd[0].replace("{home}", str(fake), 1), *cmd[1:]]
    if plan["mode"] == "home":
        for k, dst in in_home:
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(k, dst, target_is_directory=k.is_dir())  # the folder, so a file the CLI rewrites lands in the real one
        return cmd, env
    q = shlex.quote
    lines = ["set -e"]

    def mount(src: Path, dst: Path) -> None:  # make a mount point of the kind of src, then show src there
        lines.append(f"mkdir -p {q(str(dst))}" if src.is_dir() else f"mkdir -p {q(str(dst.parent))} && : > {q(str(dst))}")
        lines.append(f"mount --rbind {q(str(src))} {q(str(dst))}")

    for k, dst in in_home:
        mount(k, dst)
    # Each hidden folder gets a tmpfs that holds only what is kept under it, at the same place. The tmpfs is filled
    # in a folder of the run and then shown over the hidden folder (`mount --move` is refused in a user namespace).
    # The folder that holds the run goes last: the others are filled from it.
    for n, root in enumerate(sorted(plan["roots"], key=lambda r: is_under(run, r))):
        stage = run / "stage" / str(n)
        stage.mkdir(parents=True)
        lines.append(f"mount -t tmpfs tmpfs {q(str(stage))}")
        for src in [x for x in (fake, ws) if is_under(x, root)] + [k for k in plan["keep"] if is_under(k, root) and not is_under(k, home)]:
            mount(src, stage / src.relative_to(root))
        lines.append(f"mount --rbind {q(str(stage))} {q(str(root))}")
    lines += [f"cd {q(str(ws))}", 'exec "$@"']
    return [shutil.which("unshare"), *NAMESPACE, "sh", "-c", "\n".join(lines), "sh", *cmd], env


def keep_home(plan: dict, run: Path, dest: Path) -> str:
    """Move what the agent left in the run's home to dest, without the links to the kept folders. Returns the path or a note."""
    fake = run / "home"
    try:
        for k in plan["keep"]:
            link = fake / k.relative_to(plan["home"]) if is_under(k, plan["home"]) and k != plan["home"] else None
            if link and link.is_symlink():
                link.unlink()
        return shutil.move(str(fake), str(dest))
    except (OSError, shutil.Error) as e:
        return f"not saved: {e}"


OWN_GROUP = {} if os.name == "nt" else {"start_new_session": True}  # POSIX: a process group of its own, to kill as one


def kill_tree(proc: subprocess.Popen) -> None:
    """End the process and all it started."""
    if os.name == "nt":
        # ponytail: Windows has no process group to signal, so taskkill walks the tree from the parent. A child whose
        # parent has already ended is not found and lives on; a job object would catch it, when that is needed.
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run_setup(commands: list[str], ws: Path, timeout: int) -> str:
    """Run a case's setup commands in the workspace. Returns "" or the error that fails the run."""
    for n, command in enumerate(commands, 1):
        proc = subprocess.Popen(command, shell=True, cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                **OWN_GROUP)
        try:
            output, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_tree(proc)
            proc.communicate()
            return f"setup command {n} timed out after {timeout}s: {command}"
        if proc.returncode:
            return f"setup command {n} failed (exit {proc.returncode}): {command}: {output[-300:].strip()}"
    return ""


def make_workspace(parent: Path, skill: Path | None, files: list[str], evals_dir: Path, stand_in: bool = False) -> Path:
    ws = Path(tempfile.mkdtemp(prefix="ws-", dir=parent))
    subprocess.run(["git", "init", "-q", str(ws)], check=True)
    if skill:
        shutil.copytree(skill, ws / ".agents" / "skills" / skill.name, ignore=shutil.ignore_patterns("__pycache__"))
    if stand_in:
        (ws / "src").mkdir()
        (ws / "src" / "orders.py").write_text('def total(items):\n    return sum(i["price"] * i["qty"] for i in items)\n', encoding="utf-8")
        (ws / "pyproject.toml").write_text('[project]\nname = "orders"\nversion = "0.1.0"\n', encoding="utf-8")
    for f in files:  # paths in evals.json are relative to the folder that holds evals/
        src = evals_dir.parent / f
        if "fixture-skills" in src.parts:  # stored as SKILL.fixture.md so installers do not offer it
            if src.name == "SKILL.fixture.md":  # a case may name the file; the skill is its folder
                src = src.parent
            dst = ws / ".agents" / "skills" / src.name
            shutil.copytree(src, dst)
            (dst / "SKILL.fixture.md").rename(dst / "SKILL.md")
        elif src.is_dir():
            shutil.copytree(src, ws, dirs_exist_ok=True)
        else:
            shutil.copy(src, ws)
    return ws


def run_agent(cmd: list[str], prompt: str, ws: Path, timeout: int, transcript: Path | None, stop_on: str | None,
              max_tool_calls: int = 0, env: dict | None = None, append: bool = False) -> dict:
    """Run one prompt. Returns {"triggered", "first_skill", "model", "result", "usage", "seconds", "session_id"} or {"error"}.
    `append`: a later turn of a run, written after what the transcript already holds."""
    start = time.monotonic()
    proc = subprocess.Popen([*cmd, prompt], cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            **OWN_GROUP, env=env)

    def kill() -> None:
        kill_tree(proc)

    timed_out = threading.Event()
    timer = threading.Timer(timeout, lambda: (timed_out.set(), kill()))
    timer.start()
    out: dict = {"triggered": False, "first_skill": None, "model": None, "result": None, "usage": None, "session_id": None}
    tool_calls, capped, last_text, last_at = 0, False, "", 0.0
    log = transcript.open("a" if append else "w", encoding="utf-8") if transcript else None
    try:
        for line in proc.stdout:
            if log:
                log.write(line)
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(e, dict):
                continue
            if e.get("session_id") and not out["session_id"]:
                out["session_id"] = str(e["session_id"])
            if e.get("type") == "system":
                out["model"] = e.get("model")
            elif e.get("type") == "assistant":  # the last one is the agent's final message
                text = "".join(c.get("text", "") for c in (e.get("message") or {}).get("content") or [] if isinstance(c, dict))
                if text.strip():
                    last_text, last_at = text, time.monotonic() - start
            elif e.get("type") == "tool_call" and e.get("subtype") == "started":
                args = flat(e.get("tool_call"))
                m = SKILL_READ.search(args)
                if m and not out["first_skill"]:
                    out["first_skill"] = m.group(1)
                if stop_on and f"/{stop_on}/SKILL.md" in args:
                    out["triggered"] = True
                    kill()
                    break
                tool_calls += 1
                if max_tool_calls and tool_calls >= max_tool_calls:
                    capped = True
                    kill()
                    break
            elif e.get("type") == "result":
                out["result"], out["usage"] = last_text or e.get("result"), e.get("usage")  # `result` joins every message
                if e.get("is_error"):
                    return {"error": f"agent reported an error: {str(e.get('result'))[:300]}"}
        proc.wait()
    finally:
        timer.cancel()
        kill()
        if log:
            log.close()
    out["seconds"] = round(time.monotonic() - start, 1)
    if timed_out.is_set():
        # an agent that did its work and then hung is told apart from one still working by when it last spoke
        return {"error": f"timed out after {timeout}s; the agent's last message came {round(last_at)}s into the run", "result": last_text}
    if not out["triggered"] and not capped and out["result"] is None:
        return {"error": f"agent ended without a result (exit {proc.returncode}): {proc.stderr.read()[-300:].strip()}"}
    return out

# ---- replies in task mode: the runner answers an agent that waits for the user ----
REPLY_KEYS = ("scripted_answers", "follow_ups", "fallback_reply")  # case fields that give the runner something to say
RESUME_ARGS = "--resume {session_id}"  # the Cursor CLI's flag for going on in a chat; the one place to change it
NO_QUESTION = "NO_QUESTION"
USER_PROMPT = """You play the user in a test of an AI agent. Below is the agent's last message to you.

Rules, with no exception:
- If the message asks you nothing and does not wait for your decision, say exactly {none} and nothing else.
- Answer only what the message asks. Volunteer nothing it did not ask for.
- Take each answer from the scripted answers below, word for word: use the one whose fact the question is about.
- For a question that no scripted answer covers, say exactly: {fallback}
- Use no tool, read no file, ask nothing back, add no greeting and no comment. Reply with the answers only.

Scripted answers (JSON, fact and answer):
{answers}

The agent's last message:
<<<
{message}
>>>"""
STOP_WORDS = {"the", "and", "for", "with", "you", "your", "our", "what", "which", "who", "how", "should", "would", "that", "this",
              "are", "into", "from", "use", "used", "about", "any", "there", "whether"}


def has_replies(case: dict) -> bool:
    """A case the runner may answer: it has an answer, a follow-up or a fallback reply, and is not marked unattended."""
    return not case.get("unattended") and any(case.get(k) for k in REPLY_KEYS)


def load_hook(path: Path):
    """The functions of a hook file. `open_questions(workspace)` reads the state the skill under test keeps in the workspace
    and returns what the agent waits on the user for (questions asked and not answered, an open stop), as [{"id", "text"}, ...],
    each with an optional "fallback", the reply when no scripted answer matches; [] when it cannot tell.
    `due(workspace)`, which a hook may leave out (None then), returns {after value: bool} for the follow-ups it can time."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("reply_hook", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.open_questions, getattr(mod, "due", None)


def key_words(text: str) -> set[str]:
    """The words of a text that count. An identifier counts whole and as its parts, so that a question that names
    `late_fee_cap` or `lateFeeCap` shares late, fee and cap with a fact worded "late fee cap"."""
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text).lower()
    whole = re.findall(r"[a-z0-9_]{3,}", text)
    return {w for w in whole + [p for w in whole if "_" in w for p in w.split("_") if len(p) >= 3] if w not in STOP_WORDS}


def shared(fact: set[str], words: set[str]) -> int:
    """How many of the fact's words the question has, another form of a word included (list/listed, problem/problems)."""
    return sum(any(w == x or min(len(w), len(x)) >= 4 and (w.startswith(x) or x.startswith(w)) for x in words) for w in fact)


def scripted_reply(questions: list[dict], case: dict) -> tuple[str, list[str]]:
    """The reply to the open questions, and the source of each line: "scripted" or "fallback"."""
    # ponytail: a question is matched to a scripted answer by the words it shares with the answer's `fact` (at least
    # half of the fact's words and at least two, best match first, each answer used once). One shared word is not
    # enough: 5 of 24 real questions shared one word with a fact they were not about. A question worded with other
    # words than the fact's gets the fallback reply; a field in the hook's output that names the fact would replace this.
    answers = [(key_words(s["fact"]), s["answer"]) for s in case.get("scripted_answers") or []]
    scores = sorted((-n / len(fact), qi, ai) for qi, q in enumerate(questions) for ai, (fact, _) in enumerate(answers) if fact
                    for n in [shared(fact, key_words(q.get("text", "")))] if n >= min(2, len(fact)))
    chosen: dict[int, int] = {}  # question -> answer
    for score, qi, ai in scores:
        if -score >= 0.5 and qi not in chosen and ai not in chosen.values():
            chosen[qi] = ai
    lines, sources = [], []
    for qi, q in enumerate(questions):
        # a question the hook gives its own "fallback" (what this skill's user would say to it) gets that, not the case's
        answer = answers[chosen[qi]][1] if qi in chosen else q.get("fallback") or case.get("fallback_reply") or "No preference, use your judgement."
        sources.append("scripted" if qi in chosen else "hook" if q.get("fallback") else "fallback")
        lines.append(f"- {q.get('id', qi + 1)} ({q.get('text', '').strip()}): {answer}")
    return "My answers:\n" + "\n".join(lines), sources


def add_usage(total: dict, usage: object) -> None:
    for k, v in (usage if isinstance(usage, dict) else {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            total[k] = total.get(k, 0) + v


def ask_user_model(plan: dict, base: list[str], timeout: float, message: str, case: dict) -> dict:
    """One call of a second model that plays the user, in a run folder of its own with an empty workspace, in ask mode."""
    run = Path(tempfile.mkdtemp(prefix=RUN_PREFIX)).resolve()
    try:
        ws = run / "ws"
        ws.mkdir()
        cmd, env = confine(plan, run, ws, [*base, "--mode", "ask"])
        prompt = USER_PROMPT.format(none=NO_QUESTION, fallback=case.get("fallback_reply") or "No preference, use your judgement.",
                                    answers=json.dumps(case.get("scripted_answers") or []), message=message)
        return run_agent(cmd, prompt, ws, timeout, None, None, env=env)
    finally:
        shutil.rmtree(run, ignore_errors=True)


def replies_of(transcript: Path) -> list[str]:
    """The text of each reply recorded in a transcript, in order."""
    with transcript.open(encoding="utf-8", errors="replace") as f:
        events = [json.loads(line) for line in f if line.startswith('{"type": "eval_reply"')]
    return [e["text"] for e in events]


def converse(cmd: list[str], env: dict, prompt: str, ws: Path, transcript: Path, case: dict, turn_timeout: float, run_timeout: float,
             max_replies: int, resume_args: list[str], hook, user_model, due=None) -> dict:
    """Run a case to its end: the prompt, then a reply for as long as the agent waits for the user, up to max_replies.
    `hook(ws)` gives the open questions the skill's state shows and `due(ws)` the follow-ups whose moment it shows;
    `user_model(message, timeout)` asks the second model."""
    start, on = time.monotonic(), max_replies > 0 and has_replies(case)
    follow = [f for f in case.get("follow_ups") or [] if isinstance(f, dict) and f.get("text")] if on else []
    with_round = [f["text"] for f in follow if f.get("after") == "round"]  # said together with the first answers
    later = [f for f in follow if f.get("after") != "round"]  # each said when the agent has ended a turn and no question is open
    out: dict = {"first_skill": None, "model": None, "result": None, "usage": {}, "turns": []}
    replies: list[list[str]] = []
    asked = {"calls": 0, "usage": {}}
    message, extra, sid = prompt, [], None

    def note(event: dict) -> None:
        with transcript.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")

    while True:
        left = run_timeout - (time.monotonic() - start)
        if left <= 0:
            out["error"] = f"the run timed out after {round(run_timeout)}s, before turn {len(out['turns']) + 1}"
            break
        r = run_agent([*cmd, *extra], message, ws, min(turn_timeout, left), transcript, None, env=env, append=bool(out["turns"]))
        add_usage(out["usage"], r.get("usage"))
        out["turns"].append(r.get("result") or "")
        out["result"] = r.get("result")
        out["first_skill"], out["model"] = out["first_skill"] or r.get("first_skill"), out["model"] or r.get("model")
        if "error" in r:
            out["error"] = r["error"] + (f" (turn {len(out['turns'])})" if replies else "")
            if left < turn_timeout and r["error"].startswith("timed out"):  # the run's limit ended the turn, not the turn's
                out["error"] = f"the run timed out after {round(run_timeout)}s, in turn {len(out['turns'])}"
            break
        if not on:
            break
        text, sources, new_session = "", [], False
        try:
            questions = hook(ws) if hook else []
            ready = dict(due(ws)) if due else {}  # after value -> its moment is now (True) or not (False); others are not known
        except Exception as e:  # the hook is the eval author's code
            out["error"] = f"the reply hook failed: {type(e).__name__}: {e}"
            break
        if len(replies) >= max_replies:
            if questions or later:
                out["replies_capped"] = True  # the agent waits, or a follow-up is left, and --max-replies is used up
            break
        now = next((f for f in later if ready.get(f.get("after")) is True), None)  # the state shows the agent waits for this one
        if questions:
            text, sources = scripted_reply(questions, case)
        elif user_model and not now and "?" in (r.get("result") or ""):
            u = user_model(r["result"], min(turn_timeout, left))
            asked["calls"] += 1
            add_usage(asked["usage"], u.get("usage"))
            said = (u.get("result") or "").strip()
            note({"type": "eval_user_model", "said": said, "usage": u.get("usage"), **({"error": u["error"]} if "error" in u else {})})
            if "error" in u:
                out["user_model_error"] = u["error"]
            elif said and NO_QUESTION not in said:
                text, sources = said, ["user_model"]
        if text and with_round:
            text, sources, with_round = text + "\n\n" + "\n\n".join(with_round), sources + ["follow_up"] * len(with_round), []
        elif not text and later:
            f = now or next((f for f in later if ready.get(f.get("after")) is not False), None)
            sources = ["follow_up" if f else "follow_up_not_due"]  # only ones whose moment has not come are left: said anyway
            f = f or later[0]
            later.remove(f)
            text, new_session = f["text"], f.get("after") == "new_session"
        if not text:
            break
        sid = r.get("session_id") or sid
        if not new_session and not sid:
            out["error"] = "the agent's events carry no session_id, so the run cannot be resumed with a reply"
            break
        extra = [] if new_session else [w.replace("{session_id}", sid) for w in resume_args]
        replies.append(sources)
        note({"type": "eval_reply", "reply": len(replies), "sources": sources, "new_session": new_session, "text": text})
        message = text
    out["seconds"] = round(time.monotonic() - start, 1)
    if on:
        out["replies"] = {"count": len(replies), "sources": replies}
    if asked["calls"]:
        out["user_model"] = asked
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["trigger", "task"])
    ap.add_argument("--skill", required=True, type=Path)
    ap.add_argument("--evals-dir", type=Path)
    ap.add_argument("--out", type=Path, help="trigger: JSONL file to append runs to")
    ap.add_argument("--out-dir", type=Path, help="task: folder the workspaces and transcripts are moved to after each run")
    ap.add_argument("--runs", type=int, help="runs of each query (trigger, default 3) or of each arm of each case (task, default 1)")
    ap.add_argument("--ids", help="task: comma-separated case ids (default all)")
    ap.add_argument("--arm", choices=("both", "without", "with"), default="both",
                    help="task: run only one arm, for a rerun where the other arm's saved runs still hold (default both)")
    ap.add_argument("--parallel", type=int, default=4, help="runs at a time; task: within the baseline phase and within the with-skill phase")
    ap.add_argument("--timeout", type=int)
    ap.add_argument("--setup-timeout", type=int, default=120, help="task: seconds for each setup command of a case")
    ap.add_argument("--max-tool-calls", type=int, default=8)
    ap.add_argument("--model")
    ap.add_argument("--agent-cmd", default="cursor-agent")
    ap.add_argument("--confine", choices=["auto", "namespace", "home", "none"], default="auto",
                    help="what the agent can reach: see the text above (default auto: namespace where it can be had, else home)")
    ap.add_argument("--keep", action="append", type=Path, default=[], metavar="PATH",
                    help="repeatable; a file or folder the confined agent still needs. Under the home folder: shown at the same "
                         "place under the run's home. Under another hidden folder (namespace): shown where it is")
    ap.add_argument("--max-replies", type=int, default=3, help="task: replies the runner gives an agent that waits for the user (0: none, "
                                                               "and every prompt gets the non-interactive note)")
    ap.add_argument("--reply-hook", type=Path, help="task: file with open_questions(workspace) for the skill under test "
                                                    "(default: reply_hook.py beside the evals folder, when it is there)")
    ap.add_argument("--user-model", help="task: model that plays the user when the hook shows no open question and the agent's "
                                         "last message has a question mark (default: no such call)")
    ap.add_argument("--resume-args", default=RESUME_ARGS, help="task: words added to the agent command to go on in the same chat; "
                                                               "{session_id} is the id on the agent's events (default: %(default)r)")
    ap.add_argument("--run-timeout", type=int, help="task: seconds for a run with all its turns (default: --timeout for each turn it may have)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.runs is None:
        a.runs = 3 if a.mode == "trigger" else 1
    if a.runs < 1 or a.max_replies < 0:
        print("--runs must be 1 or more, --max-replies 0 or more", file=sys.stderr)
        return 2

    skill = a.skill.resolve()
    evals_dir = (a.evals_dir or Path(__file__).resolve().parent.parent / skill.name / "evals").resolve()
    if not (skill / "SKILL.md").is_file() or not evals_dir.is_dir():
        print(f"need {skill}/SKILL.md and {evals_dir}/", file=sys.stderr)
        return 2
    if (a.mode == "trigger" and not a.out) or (a.mode == "task" and not a.out_dir):
        print("trigger needs --out, task needs --out-dir", file=sys.stderr)
        return 2
    # Windows: a backslash is part of a path, not an escape; quotes still group words and are then taken off
    words = shlex.split(a.agent_cmd) if os.name != "nt" else [w.strip('"') for w in shlex.split(a.agent_cmd, posix=False)]
    base = [*words, "-p", "--trust", "--output-format", "stream-json"]
    model = ["--model", a.model] if a.model else []
    hide = [*repo_roots(skill), evals_dir] + ([a.out_dir] if a.mode == "task" else [])
    plan, note = plan_confinement(a.confine, base, [k.expanduser() for k in a.keep], hide)
    if plan is None:
        print(note, file=sys.stderr)
        return 2
    if note:
        print(note, file=sys.stderr)
    confined = plan["mode"] != "none"
    if confined:
        base = plan["cmd"]
    shown = {"confine": plan["mode"], **({"keep": [str(k) for k in plan["keep"]]} if confined else {}),
             **({"hidden": [str(r) for r in plan["roots"]]} if plan["mode"] == "namespace" else {})}

    if a.mode == "trigger":
        queries = json.loads((evals_dir / "trigger_evals.json").read_text(encoding="utf-8"))
        jobs = [(q, n) for q in queries for n in range(a.runs)]
        if a.dry_run:
            print(json.dumps({"would_run": len(jobs), "command": [*base, *model, "--mode", "ask", "<query>"], **shown}))
            return 0
        installed = Path.home() / ".agents" / "skills" / skill.name
        if not confined and installed.exists():
            print(f"{installed} exists; remove it first (this command installs the copy under test there for the run)", file=sys.stderr)
            return 2
        lock = threading.Lock()
        errors = []

        def one(job: tuple[dict, int]) -> None:
            q, _ = job
            run = Path(tempfile.mkdtemp(prefix=RUN_PREFIX)).resolve()
            try:
                ws = make_workspace(run, None, [], evals_dir, stand_in=True)
                if confined:  # the skill is installed in the run's own home, so the user's home is not touched
                    shutil.copytree(skill, run / "home" / ".agents" / "skills" / skill.name, ignore=shutil.ignore_patterns("__pycache__"))
                cmd, env = confine(plan, run, ws, [*base, *model, "--mode", "ask"])
                r = run_agent(cmd, q["query"], ws, a.timeout or 180, None, skill.name, a.max_tool_calls, env)
            finally:
                shutil.rmtree(run, ignore_errors=True)
            row = {"query": q["query"], "should_trigger": q["should_trigger"], **r}
            row.pop("result", None), row.pop("usage", None)
            with lock:
                if "error" in r:
                    errors.append(row)
                    print(json.dumps(row), file=sys.stderr)
                with (a.out.with_name(a.out.name + ".errors.jsonl") if "error" in r else a.out).open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")

        if not confined:
            shutil.copytree(skill, installed, ignore=shutil.ignore_patterns("__pycache__"))
        try:
            with ThreadPoolExecutor(a.parallel) as pool:
                list(pool.map(one, jobs))
        finally:
            if not confined:
                shutil.rmtree(installed, ignore_errors=True)
        print(json.dumps({"runs": len(jobs), "failed": len(errors), "out": str(a.out), "confine": plan["mode"]}))
        return 1 if errors else 0

    cases = json.loads((evals_dir / "evals.json").read_text(encoding="utf-8"))["evals"]
    if a.ids:
        want = {int(i) for i in a.ids.split(",")}
        cases = [c for c in cases if c["id"] in want]
    setups, notes = {}, {}
    for c in cases:
        s = c.get("setup")
        if isinstance(s, str):
            if s.strip():
                notes[str(c["id"])] = s
        elif isinstance(s, list) and all(isinstance(x, str) for x in s):
            setups[str(c["id"])] = s
        elif s is not None:
            print(f"case {c['id']}: setup must be a list of shell commands, or text (a note that is not run)", file=sys.stderr)
            return 2
    hook_file = a.reply_hook or evals_dir.parent / "reply_hook.py"
    hook = due = None
    if a.max_replies and (a.reply_hook or hook_file.is_file()):
        try:
            hook, due = load_hook(hook_file)
        except Exception as e:  # a file that is not there, does not parse or has no open_questions
            print(f"--reply-hook {hook_file}: {type(e).__name__}: {e}", file=sys.stderr)
            return 2
    resume_args = shlex.split(a.resume_args)
    answered = [c["id"] for c in cases if a.max_replies and has_replies(c)]

    def label(c: dict, arm: str, n: int) -> str:
        return f"{c['id']}-{arm}" + (f"-r{n}" if a.runs > 1 else "")

    # every baseline first, of every case and every repeat: see the docstring
    jobs = [(c, arm, n) for arm in ("without", "with") if a.arm in ("both", arm) for c in cases for n in range(1, a.runs + 1)]
    if a.dry_run:
        print(json.dumps({"would_run": [label(*j) for j in jobs], "command": [*base, *model, "--force", "--sandbox", "enabled", "<prompt>"],
                          "replies": {"max": a.max_replies, "cases": answered, "hook": str(hook_file) if hook else None, "hook_due": bool(due),
                                      "user_model": a.user_model, "resume": resume_args},
                          "setup": setups, "setup_timeout": a.setup_timeout, "setup_notes_not_run": notes, **shown}))
        return 0
    for cid, note in notes.items():
        print(f"NOTE case {cid}: its setup is text and was not run. Do by hand what it asks: {note}", file=sys.stderr)
    installed = Path.home() / ".agents" / "skills" / skill.name
    if not confined and installed.exists():
        print(f"WARNING: {installed} exists, so every baseline can load the skill under test. Remove it for a clean baseline.", file=sys.stderr)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    out_dir = a.out_dir.resolve()

    def one_task(job: tuple[dict, str, int]) -> dict:
        c, arm, n = job
        parent = Path(tempfile.mkdtemp(prefix=RUN_PREFIX)).resolve()  # not under out_dir: another run cannot find it there
        try:
            ws = make_workspace(parent, skill if arm == "with" else None, c.get("files", []), evals_dir)
            transcript = parent / "transcript.jsonl"
            failed = run_setup(setups.get(str(c["id"]), []), ws, a.setup_timeout)  # not confined: the eval author's commands
            if failed:
                r = {"error": failed}
            else:
                cmd, env = confine(plan, parent, ws, [*base, *model, "--force", "--sandbox", "enabled"])
                on, turn = c["id"] in answered, a.timeout or 1200
                user = (lambda message, limit: ask_user_model(plan, [*base, "--model", a.user_model], limit, message, c)) if a.user_model else None
                r = converse(cmd, env, c["prompt"] + ("" if on else NON_INTERACTIVE), ws, transcript, c, turn,
                             a.run_timeout or turn * (1 + (a.max_replies if on else 0)), a.max_replies, resume_args, hook, user, due)
            row = {"id": c["id"], "arm": arm, "run": n, "confinement": plan["mode"], "run_workspace": str(ws)}
            if str(c["id"]) in notes:
                row["setup_note_not_applied"] = True  # its setup is text: nothing here did what it asks
            if transcript.is_file():
                row["skills_loaded"], row["outside_paths"] = scan_transcript(transcript, ws, parent / "home" if confined else None)
                if arm == "without":
                    why = contamination(row["outside_paths"], skill, evals_dir, out_dir, parent)
                    row["baseline_contaminated"] = bool(why)
                    if why:
                        row["contamination_reason"] = why
            run_dir = out_dir / label(c, arm, n)
            run_dir.mkdir(exist_ok=True)
            said = r.get("result")
            if (r.get("replies") or {}).get("count"):  # every turn's last message, with the reply that followed it
                said = "\n\n".join(f"## Turn {n}\n\n{text}" + (f"\n\n## Reply {n} ({', '.join(r['replies']['sources'][n - 1])})\n\n{reply}" if reply else "")
                                   for n, (text, reply) in enumerate(zip(r["turns"], [*replies_of(transcript), ""] + [""] * len(r["turns"])), 1))
            (run_dir / "result.md").write_text("\n\n".join(x for x in (said, r.get("error")) if x), encoding="utf-8")
            if transcript.is_file():
                shutil.copyfile(transcript, run_dir / "transcript.jsonl")
            row["workspace"] = shutil.move(str(ws), str(run_dir / ws.name))
            if confined and (parent / "home").is_dir():
                row["home"] = keep_home(plan, parent, run_dir / "home")
        finally:
            shutil.rmtree(parent, ignore_errors=True)
        r.pop("result", None), r.pop("turns", None)
        return {**row, **r}

    rows = []
    for arm in ("without", "with"):  # the two arms of a case never run at the same time
        with ThreadPoolExecutor(a.parallel) as pool:
            rows += list(pool.map(one_task, [j for j in jobs if j[1] == arm]))
    order = {c["id"]: n for n, c in enumerate(cases)}
    rows.sort(key=lambda r: (order[r["id"]], r["arm"], r["run"]))
    (out_dir / "summary.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(rows, indent=2))
    for r in rows:
        if r.get("baseline_contaminated"):
            name = label({"id": r["id"]}, "without", r["run"])
            print(f"WARNING: baseline {name} is contaminated, do not use it as a baseline. It named {r['contamination_reason']}", file=sys.stderr)
    return 1 if any("error" in r for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
