#!/usr/bin/env python3
"""Run a skill's trigger evals and task evals in a headless agent CLI. Standard library only.

Built and checked against the Cursor CLI (`cursor-agent`). Each run gets a fresh temporary workspace outside
this repository. The agent also sees whatever skills and plugins are installed for the user on this machine,
so results depend on the machine as well as the skill. The agent CLI cannot be confined to its workspace: task
mode keeps the runs apart and reports what each one touched, and it cannot stop a read or a write.

  trigger  Runs every query in trigger_evals.json N times in read-only mode. A run counts as triggered when the
           agent starts a tool call that names `<name>/SKILL.md`; the run is stopped at that point, or after
           --max-tool-calls tool calls without one (default 8), or at the agent's answer. For the length of
           the command the skill is installed for the user, at ~/.agents/skills/<name>/, and removed at the
           end; the command refuses to start if that folder already exists. The workspace holds a two-file
           stand-in project and no skill. (A skill inside the workspace is read as part of "this repo" by any
           question about the repo, which is not a trigger.) Appends one line per run to --out:
           {"query", "should_trigger", "triggered", "first_skill", "seconds", "model"}.
  task     Runs evals.json cases to completion, once without the skill and once with it (copied to
           `.agents/skills/<name>/` in the workspace), with writes allowed. It does not grade: read each
           workspace against the case's expectations.
           Order: every baseline ("without") run first, then every "with" run, so no copy of the skill made by
           this command exists while a baseline runs, and the two arms of a case never run at the same time.
           --parallel applies inside each of the two phases.
           Place: each run works in its own temporary folder (`skill-eval-run-*` under the system temp folder),
           not under --out-dir. When the run ends, its workspace and transcript are moved to
           --out-dir/<id>-<arm>/ and the temporary folder is removed. Paths inside the transcript are the
           temporary ones; the summary gives both (`run_workspace`, `workspace`).
           Setup: a case's `setup`, when it is a list of shell commands, is run in the workspace before the
           agent starts, each with --setup-timeout seconds (default 120). A command that fails or times out
           fails that run with an error and the agent is not started. A `setup` that is text is a note for
           the person running the evals: it is printed and not run.
           Summary (stdout and --out-dir/summary.json), per run: `first_skill` and `skills_loaded` (every
           `<name>/SKILL.md` the agent named in a tool call, in order), `outside_paths` (paths outside the
           workspace named in its tool calls) and, for a baseline, `baseline_contaminated` with
           `contamination_reason` when it named the skill under test (a folder of that name anywhere on disk),
           the evals folder, --out-dir or another run's temporary folder. Each contaminated baseline also gets
           a WARNING line on stderr, and so does a copy of the skill installed at ~/.agents/skills/<name>/.
           Limits of that scan: it reads the arguments of the tool calls in the transcript, not what the
           tools did. A path counts when it is the value of a path argument, or is written out in a shell
           command (absolute, `~/`, `$HOME/` or `../`). A path built by the shell (a variable, a glob, `cd`
           then a relative name), a recursive search started from a parent folder, and anything a script
           the agent runs opens by itself are not seen; text in a shell command that only looks like a path
           is listed. The host's tool-output cache for the run's own workspace counts as inside. A host's
           built-in skills are listed in `skills_loaded` and do not set the flag. So a clean flag is not
           proof of a clean baseline: read `outside_paths` and the transcript before trusting one.

Usage:
  python3 dev/authoring-agent-skills/run_evals.py trigger --skill skills/<name> --out runs.jsonl [--runs 3]
  python3 dev/authoring-agent-skills/run_evals.py task --skill skills/<name> --out-dir DIR [--ids 1,3]
Common flags: --evals-dir DIR (default dev/<name>/evals), --parallel N (default 4), --timeout SECONDS,
  --model NAME, --agent-cmd "..." (default "cursor-agent"), --dry-run (print the planned runs in their order,
  the agent command and, for task, the setup commands and notes; start nothing and write nothing).
Runs that fail or time out are written to stderr and to <out>.errors.jsonl, never counted as "not triggered".
Exit codes: 0 all runs finished, 1 some runs failed (a failed setup command included), 2 bad input.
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


def slug(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", path).strip("-")


def scan_transcript(transcript: Path, ws: Path) -> tuple[list[str], list[str]]:
    """(skills loaded, paths outside the workspace) named in the tool calls of a stream-json transcript."""
    ws_s, home = str(ws), str(Path.home())
    own, parent = slug(ws_s), slug(str(ws.parent))
    skills: list[str] = []
    found: set[str] = set()

    def add(raw: str, whole: bool) -> None:
        for m in ([raw] if whole else PATH_IN_TEXT.findall(raw)):
            m = re.sub(r"^(~|\$HOME|\$\{HOME\})(?=/|$)", lambda _: home, m)
            p = os.path.normpath(os.path.join(ws_s, m))
            if p == "/" or p.startswith("/dev/") or p == ws_s or p.startswith(ws_s + os.sep):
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

    with transcript.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(e, dict) or e.get("type") != "tool_call" or e.get("subtype") != "started":
                continue
            for name in SKILL_NAMED.findall(json.dumps(e.get("tool_call"))):
                if name not in skills:
                    skills.append(name)
            walk(e.get("tool_call"))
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


def run_setup(commands: list[str], ws: Path, timeout: int) -> str:
    """Run a case's setup commands in the workspace. Returns "" or the error that fails the run."""
    for n, command in enumerate(commands, 1):
        proc = subprocess.Popen(command, shell=True, cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                start_new_session=True)
        try:
            output, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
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
            dst = ws / ".agents" / "skills" / src.name
            shutil.copytree(src, dst)
            (dst / "SKILL.fixture.md").rename(dst / "SKILL.md")
        elif src.is_dir():
            shutil.copytree(src, ws, dirs_exist_ok=True)
        else:
            shutil.copy(src, ws)
    return ws


def run_agent(cmd: list[str], prompt: str, ws: Path, timeout: int, transcript: Path | None, stop_on: str | None,
              max_tool_calls: int = 0) -> dict:
    """Run one prompt. Returns {"triggered", "first_skill", "model", "result", "usage", "seconds"} or {"error"}."""
    start = time.monotonic()
    proc = subprocess.Popen([*cmd, prompt], cwd=ws, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            start_new_session=True)

    def kill() -> None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    timed_out = threading.Event()
    timer = threading.Timer(timeout, lambda: (timed_out.set(), kill()))
    timer.start()
    out: dict = {"triggered": False, "first_skill": None, "model": None, "result": None, "usage": None}
    tool_calls, capped = 0, False
    log = transcript.open("w", encoding="utf-8") if transcript else None
    try:
        for line in proc.stdout:
            if log:
                log.write(line)
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get("type") == "system":
                out["model"] = e.get("model")
            elif e.get("type") == "tool_call" and e.get("subtype") == "started":
                args = json.dumps(e.get("tool_call"))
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
                out["result"], out["usage"] = e.get("result"), e.get("usage")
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
        return {"error": f"timed out after {timeout}s"}
    if not out["triggered"] and not capped and out["result"] is None:
        return {"error": f"agent ended without a result (exit {proc.returncode}): {proc.stderr.read()[-300:].strip()}"}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["trigger", "task"])
    ap.add_argument("--skill", required=True, type=Path)
    ap.add_argument("--evals-dir", type=Path)
    ap.add_argument("--out", type=Path, help="trigger: JSONL file to append runs to")
    ap.add_argument("--out-dir", type=Path, help="task: folder the workspaces and transcripts are moved to after each run")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--ids", help="task: comma-separated case ids (default all)")
    ap.add_argument("--parallel", type=int, default=4, help="runs at a time; task: within the baseline phase and within the with-skill phase")
    ap.add_argument("--timeout", type=int)
    ap.add_argument("--setup-timeout", type=int, default=120, help="task: seconds for each setup command of a case")
    ap.add_argument("--max-tool-calls", type=int, default=8)
    ap.add_argument("--model")
    ap.add_argument("--agent-cmd", default="cursor-agent")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    skill = a.skill.resolve()
    evals_dir = (a.evals_dir or Path(__file__).resolve().parent.parent / skill.name / "evals").resolve()
    if not (skill / "SKILL.md").is_file() or not evals_dir.is_dir():
        print(f"need {skill}/SKILL.md and {evals_dir}/", file=sys.stderr)
        return 2
    if (a.mode == "trigger" and not a.out) or (a.mode == "task" and not a.out_dir):
        print("trigger needs --out, task needs --out-dir", file=sys.stderr)
        return 2
    base = [*shlex.split(a.agent_cmd), "-p", "--trust", "--output-format", "stream-json"]
    if a.model:
        base += ["--model", a.model]

    if a.mode == "trigger":
        queries = json.loads((evals_dir / "trigger_evals.json").read_text(encoding="utf-8"))
        jobs = [(q, n) for q in queries for n in range(a.runs)]
        if a.dry_run:
            print(json.dumps({"would_run": len(jobs), "command": [*base, "--mode", "ask", "<query>"]}))
            return 0
        installed = Path.home() / ".agents" / "skills" / skill.name
        if installed.exists():
            print(f"{installed} exists; remove it first (this command installs the copy under test there for the run)", file=sys.stderr)
            return 2
        tmp = Path(tempfile.mkdtemp(prefix="trigger-evals-"))
        lock = threading.Lock()
        errors = []

        def one(job: tuple[dict, int]) -> None:
            q, _ = job
            ws = make_workspace(tmp, None, [], evals_dir, stand_in=True)
            r = run_agent([*base, "--mode", "ask"], q["query"], ws, a.timeout or 180, None, skill.name, a.max_tool_calls)
            shutil.rmtree(ws, ignore_errors=True)
            row = {"query": q["query"], "should_trigger": q["should_trigger"], **r}
            row.pop("result", None), row.pop("usage", None)
            with lock:
                if "error" in r:
                    errors.append(row)
                    print(json.dumps(row), file=sys.stderr)
                with (a.out.with_name(a.out.name + ".errors.jsonl") if "error" in r else a.out).open("a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")

        shutil.copytree(skill, installed, ignore=shutil.ignore_patterns("__pycache__"))
        try:
            with ThreadPoolExecutor(a.parallel) as pool:
                list(pool.map(one, jobs))
        finally:
            shutil.rmtree(installed, ignore_errors=True)
            shutil.rmtree(tmp, ignore_errors=True)
        print(json.dumps({"runs": len(jobs), "failed": len(errors), "out": str(a.out)}))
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
    jobs = [(c, arm) for arm in ("without", "with") for c in cases]  # every baseline first: see the docstring
    if a.dry_run:
        print(json.dumps({"would_run": [f"{c['id']}-{arm}" for c, arm in jobs], "command": [*base, "--force", "--sandbox", "enabled", "<prompt>"],
                          "setup": setups, "setup_timeout": a.setup_timeout, "setup_notes_not_run": notes}))
        return 0
    for cid, note in notes.items():
        print(f"NOTE case {cid}: its setup is text and was not run. Do by hand what it asks: {note}", file=sys.stderr)
    installed = Path.home() / ".agents" / "skills" / skill.name
    if installed.exists():
        print(f"WARNING: {installed} exists, so every baseline can load the skill under test. Remove it for a clean baseline.", file=sys.stderr)
    a.out_dir.mkdir(parents=True, exist_ok=True)
    out_dir = a.out_dir.resolve()

    def one_task(job: tuple[dict, str]) -> dict:
        c, arm = job
        parent = Path(tempfile.mkdtemp(prefix=RUN_PREFIX)).resolve()  # not under out_dir: another run cannot find it there
        try:
            ws = make_workspace(parent, skill if arm == "with" else None, c.get("files", []), evals_dir)
            transcript = parent / "transcript.jsonl"
            failed = run_setup(setups.get(str(c["id"]), []), ws, a.setup_timeout)
            r = {"error": failed} if failed else run_agent([*base, "--force", "--sandbox", "enabled"], c["prompt"] + NON_INTERACTIVE, ws,
                                                             a.timeout or 1200, transcript, None)
            row = {"id": c["id"], "arm": arm, "run_workspace": str(ws)}
            if transcript.is_file():
                row["skills_loaded"], row["outside_paths"] = scan_transcript(transcript, ws)
                if arm == "without":
                    why = contamination(row["outside_paths"], skill, evals_dir, out_dir, parent)
                    row["baseline_contaminated"] = bool(why)
                    if why:
                        row["contamination_reason"] = why
            run_dir = out_dir / f"{c['id']}-{arm}"
            run_dir.mkdir(exist_ok=True)
            (run_dir / "result.md").write_text(r.get("result") or r.get("error", ""), encoding="utf-8")
            if transcript.is_file():
                shutil.copyfile(transcript, run_dir / "transcript.jsonl")
            row["workspace"] = shutil.move(str(ws), str(run_dir / ws.name))
        finally:
            shutil.rmtree(parent, ignore_errors=True)
        r.pop("result", None), r.pop("triggered", None)
        return {**row, **r}

    rows = []
    for arm in ("without", "with"):  # the two arms of a case never run at the same time
        with ThreadPoolExecutor(a.parallel) as pool:
            rows += list(pool.map(one_task, [j for j in jobs if j[1] == arm]))
    order = {c["id"]: n for n, c in enumerate(cases)}
    rows.sort(key=lambda r: (order[r["id"]], r["arm"]))
    (out_dir / "summary.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(rows, indent=2))
    for r in rows:
        if r.get("baseline_contaminated"):
            print(f"WARNING: baseline {r['id']}-without is contaminated, do not use it as a baseline. It named {r['contamination_reason']}", file=sys.stderr)
    return 1 if any("error" in r for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
