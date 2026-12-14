#!/usr/bin/env python3
"""Long-task benchmark for atomic-decompose: one graded job, run with and without the skill.

The job is `commit0-multilib-tdd` of LHTB: three Python libraries with every function body removed, to be
written again from their docstrings; the score is how many of 784 hidden tests pass. Harbor runs the Pi
agent on it in a Docker container, against a model endpoint you name, with the context window you name.

  python3 bench.py check                      what this machine lacks, and a self-check of the summary
  python3 bench.py mock                       a stand-in model on port 8765, to try the harness for free
  python3 bench.py run bare  --base-url ... --model ... --context 64000
  python3 bench.py run skill --base-url ... --model ... --context 64000
  python3 bench.py run fresh --base-url ... --model ... --context 64000
  python3 bench.py summary                    the summary of every run so far, to copy back
  python3 bench.py analyze                    what the logs show beyond the score, to copy back

README.md beside this file says what each arm is and what to send back.
"""
import argparse
import collections
import datetime
import glob
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import xml.etree.ElementTree

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.normpath(os.path.join(HERE, "..", "..", "..", "skills", "atomic-decompose"))
PINS = {"harbor": ("https://github.com/laude-institute/harbor.git", "a05affba3e7ac7720a5b7244f73f3989a39b27b0"),
        "LHTB": ("https://github.com/zli12321/LHTB.git", "425ca40b302fd0ee64d877fc81a614d89018879a")}
TASK = "commit0-multilib-tdd"
ARMS = ("bare", "skill", "fresh")
# Pi is put into an image of our own, built on the task's. Installing it during the run would need GitHub and
# npm open in the container, and the agent could then fetch the three libraries it is to write.
BASE_IMAGE = "zli12321/lhtb-commit0-multilib-tdd:20260615"
DOCKERFILE = """FROM {base}
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
# Every pytest run under /app has a per-test limit, so a deadlock in the agent's tests or code fails and does
# not hang the run (2026-12-13: one pytest deadlock used 4 h 18 min of a 5 h run). A --timeout flag still
# wins (gate.py passes --timeout=30).
RUN printf '[pytest]\\ntimeout = 120\\ntimeout_method = signal\\n' > /app/pytest.ini
SHELL ["/bin/bash", "-c"]
RUN curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.2/install.sh | env -u NODE_VERSION bash \\
    && . "$HOME/.nvm/nvm.sh" && nvm install 22 && nvm alias default 22 \\
    && npm install -g --ignore-scripts @earendil-works/pi-coding-agent@{pi} && pi --version
"""
SKILL_HOME = "~/.agents/skills/atomic-decompose"  # where Harbor puts a skill for Pi
EXEC_SESSIONS = "/logs/agent/pi/exec-sessions"

ALONE = ("\n## How to work\n\nNobody is available to answer questions or approve a plan. Do not stop to ask: "
         "do the work directly and finish it. Never leave a command able to block forever: run test suites with "
         "a per-test timeout (pytest --timeout, or the container default), wrap anything long-running in "
         "`timeout <seconds>`, and when writing code that waits, loops or locks, give every wait a deadline so "
         "a bug surfaces as an error instead of a hang.\n")
USE_SKILL = (f"\nUse the `atomic-decompose` skill for this task. It is installed at `{SKILL_HOME}/`: read its "
             "`SKILL.md` first and follow it.\n")
USE_FRESH = ("\nRun `start` with `--mode delegate --max-parallel 1`. You have no tool that starts another agent, "
             f"so start each executor from the shell: `sh {SKILL_HOME}/bench-exec.sh '<the prompt, unchanged>'`. "
             "It runs a fresh agent on that prompt in the foreground and prints its reply when it has finished. "
             "That can take a long time: wait for it, and do not do the brief yourself.\n")
EXEC_SH = """#!/bin/sh
# Starts a fresh Pi session on one prompt, on the model of this run, and prints its reply.
. ~/.nvm/nvm.sh
mkdir -p {sessions}
printf '%s' "$1" | PI_CODING_AGENT_DIR=/tmp/harbor-pi-agent pi --print --provider harbor-endpoint \\
    --model {model} --session-dir {sessions}
"""


def sh(*cmd, cwd=None):
    subprocess.run(cmd, cwd=cwd, check=True)


def fetch(home):
    """Harbor and LHTB at their pinned commits, under `home`."""
    for name, (url, sha) in PINS.items():
        dest = os.path.join(home, name)
        if not os.path.isdir(os.path.join(dest, ".git")):
            sh("git", "clone", "--quiet", url, dest)
        if subprocess.run(["git", "rev-parse", "HEAD"], cwd=dest, capture_output=True, text=True).stdout.strip() != sha:
            sh("git", "fetch", "--quiet", "origin", cwd=dest)
            sh("git", "checkout", "--quiet", sha, cwd=dest)


def build_image(home, pi):
    """The task's image with Pi in it; built once per Pi version."""
    text = DOCKERFILE.format(base=BASE_IMAGE, pi=pi)
    tag = f"ad-bench-commit0-pi:{re.sub(r'[^A-Za-z0-9_.-]', '-', pi)}-{hashlib.sha256(text.encode()).hexdigest()[:8]}"
    if subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode != 0:
        folder = os.path.join(home, "image")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "Dockerfile"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"building {tag} (once)", flush=True)
        sh("docker", "build", "--quiet", "-t", tag, folder)
    return tag


def build_task(home, arm, hours, image):
    """A copy of the task for one arm: the time limit, our image, and what the arm's instruction adds."""
    dest = os.path.join(home, "tasks", arm, TASK)
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(os.path.join(home, "LHTB", "tasks", TASK), dest)
    toml = os.path.join(dest, "task.toml")
    text = open(toml, encoding="utf-8").read()
    new, n = re.subn(r"(\[agent\][^\[]*?timeout_sec\s*=\s*)[\d.]+", rf"\g<1>{hours * 3600:.1f}", text)
    new, m = re.subn(r'(\[environment\][^\[]*?docker_image\s*=\s*)"[^"]*"', rf'\g<1>"{image}"', new)
    if n != 1 or m != 1:
        sys.exit(f"{toml}: no [agent] timeout_sec or [environment] docker_image to set; the pinned task has changed")
    open(toml, "w", encoding="utf-8").write(new)
    with open(os.path.join(dest, "instruction.md"), "a", encoding="utf-8") as f:
        f.write(ALONE + (USE_SKILL if arm != "bare" else "") + (USE_FRESH if arm == "fresh" else ""))
    return dest


def build_skill(home, arm, model):
    """A copy of this checkout's skill; the `fresh` arm's copy also holds the script that starts an executor."""
    dest = os.path.join(home, "skill", arm, "atomic-decompose")
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(SKILL, dest, ignore=shutil.ignore_patterns("__pycache__"))
    if arm == "fresh":
        with open(os.path.join(dest, "bench-exec.sh"), "w", encoding="utf-8", newline="\n") as f:
            f.write(EXEC_SH.format(model=shlex_quote(model), sessions=EXEC_SESSIONS))
    return dest


def shlex_quote(s):
    import shlex
    return shlex.quote(s)


def cmd_run(a):
    home = os.path.abspath(os.path.expanduser(a.home))
    os.makedirs(home, exist_ok=True)
    missing = lacking()
    if missing:
        sys.exit("cannot run: " + "; ".join(missing))
    fetch(home)
    task = build_task(home, a.arm, a.hours, build_image(home, a.pi))
    out = os.path.join(home, "runs", f"{a.arm}-{datetime.datetime.now():%Y%m%d-%H%M%S}")
    host = urllib.parse.urlsplit(a.base_url).hostname
    if not host or host in ("localhost", "127.0.0.1"):
        sys.exit(f"--base-url {a.base_url}: the agent runs in a container, where localhost is the container "
                 "itself. Give the address of the machine the model runs on (README.md, 'The model endpoint')")
    cmd = ["uvx", "--from", os.path.join(home, "harbor"), "harbor", "run", "--path", task, "--agent", "pi",
           "--model", f"openai/{a.model}", "--base-url", a.base_url, "--api-key-name", "OPENAI_API_KEY",
           "--api-format", "openai_chat_completions", "--ak", f"context_window={a.context}",
           "--ak", "skip_install=true", "--yes", "--jobs-dir", out, "--allow-environment-host", host]
    if a.max_output:
        cmd += ["--ak", f"max_output_tokens={a.max_output}"]
    cmd += ["--artifact", "/app/mytests"]  # the agent's own tests, to compare their quality afterwards
    if a.arm != "bare":
        cmd += ["--skill", build_skill(home, a.arm, a.model), "--artifact", "/app/.atomic-decompose"]
    env = dict(os.environ)
    env.setdefault("OPENAI_API_KEY", "none")  # Pi wants a key variable even when the endpoint asks for none
    os.makedirs(out)
    with open(os.path.join(out, "bench.json"), "w", encoding="utf-8") as f:
        json.dump({"arm": a.arm, "model": a.model, "context": a.context, "hours": a.hours, "pi": a.pi,
                   "skill_version": skill_version()}, f)
    print(f"run folder: {out}\nthis takes up to {a.hours} hours, plus grading; leave it running", flush=True)
    code = subprocess.run(cmd, env=env).returncode
    print(summary(out))
    return code


def skill_version():
    m = re.search(r"^\s*version:\s*(\S+)", open(os.path.join(SKILL, "SKILL.md"), encoding="utf-8").read(), re.M)
    return m.group(1) if m else "?"


def lacking():
    out = []
    for tool, why in (("git", "fetches Harbor and the benchmark"), ("docker", "the task runs in a container"),
                      ("uvx", "runs Harbor (install uv: https://docs.astral.sh/uv/)")):
        if not shutil.which(tool):
            out.append(f"`{tool}` is not installed: it {why}")
    if shutil.which("docker") and subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        out.append("`docker info` fails: start Docker, and in WSL turn on its WSL integration for this distribution")
    return out


# ------------------------------------------------------------------ summary

def read_jsonl(path):
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if isinstance(e, dict):
                out.append(e)
    return out


def session_counts(events):
    """What one Pi session file shows: model turns, tool calls, and how often the context was compacted."""
    turns = [e["message"] for e in events if e.get("type") == "message"
             and isinstance(e.get("message"), dict) and e["message"].get("role") == "assistant"]
    calls = sum(1 for m in turns for b in (m.get("content") or []) if isinstance(b, dict) and b.get("type") == "toolCall")
    return {"turns": len(turns), "tool_calls": calls,
            "compactions": sum(1 for e in events if e.get("type") == "compaction")}


def engine_counts(state, record):
    """What the skill's saved task shows: the plan's size, what finished, and how often the plan was changed."""
    items = [it for it in state.get("items", []) if it.get("status") != "dropped"]
    return {"items": len(items), "done": sum(1 for it in items if it.get("status") == "done"),
            "status": state.get("status"), "runs": len(state.get("runs", [])),
            "plan_changes": sum(1 for e in record if e.get("event") == "plan_changed"),
            "found": [it["found"] for it in items if it.get("found")]}


def minutes(span):
    if not span or not span.get("started_at") or not span.get("finished_at"):
        return None
    t = [datetime.datetime.fromisoformat(span[k].replace("Z", "+00:00")) for k in ("started_at", "finished_at")]
    return round((t[1] - t[0]).total_seconds() / 60, 1)


def summary(run_dir):
    lines = [f"== {os.path.basename(run_dir)}"]
    try:
        lines.append("   " + json.dumps(json.load(open(os.path.join(run_dir, "bench.json"), encoding="utf-8"))))
    except (OSError, ValueError):
        pass
    trials = sorted(glob.glob(os.path.join(run_dir, "*", "*__*", "")))
    if not trials:
        return "\n".join(lines + ["   no trial folder: the run did not start (see the output above)"])
    trial = trials[-1]
    try:
        res = json.load(open(os.path.join(trial, "result.json"), encoding="utf-8"))
    except (OSError, ValueError):
        res = {}
    if res.get("exception_info"):
        lines.append("   ended with: " + json.dumps(res["exception_info"])[:400])
    use = res.get("agent_result") or {}
    lines.append(f"   agent minutes: {minutes(res.get('agent_execution'))}; tokens in {use.get('n_input_tokens')}, "
                 f"cached {use.get('n_cache_tokens')}, out {use.get('n_output_tokens')}")
    try:
        score = json.load(open(os.path.join(trial, "verifier", "score_breakdown.json"), encoding="utf-8"))
        per = "; ".join(f"{lib} {v['passed']}/{v['expected_total']}" for lib, v in score["per_library"].items())
        lines.append(f"   SCORE {score['total_passed']}/{score['expected_total']}  ({per})")
    except (OSError, ValueError, KeyError):
        lines.append("   not graded")
    for label, pattern in (("main session", "agent/pi/sessions/*.jsonl"), ("executor sessions", "agent/pi/exec-sessions/*.jsonl")):
        files = sorted(glob.glob(os.path.join(trial, pattern)))
        if files:
            counts = [session_counts(read_jsonl(f)) for f in files]
            lines.append(f"   {label}: {len(files)} file(s), " + ", ".join(
                f"{k} {sum(c[k] for c in counts)}" for k in ("turns", "tool_calls", "compactions")))
    for state, record in saved_tasks(trial):
        lines.append("   engine: " + json.dumps(engine_counts(state, record)))
    return "\n".join(lines)


def saved_tasks(trial):
    """[(state, record)] of the skill's task folders among the trial's artifacts. os.walk, because the `**` of
    glob skips a folder whose name starts with a dot, and `.atomic-decompose` does."""
    out = []
    for folder, _, files in sorted(os.walk(os.path.join(trial, "artifacts"))):
        if "state.json" in files and ".atomic-decompose" in folder:
            rec = os.path.join(folder, "record.jsonl")
            out.append((json.load(open(os.path.join(folder, "state.json"), encoding="utf-8")),
                        read_jsonl(rec) if os.path.isfile(rec) else []))
    return out


# ------------------------------------------------------------------ analyze

LIBS = ("tinydb", "sortedcontainers", "cachetools")
TEST_RUN = re.compile(r"\bpytest\b|gate\.py")
ENGINE = re.compile(r"decompose\.py\s+([a-z]+)")


def stamp(text):
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def session_steps(events):
    """[(minute, name, arguments)] in order: each tool call of the session, and `compaction` where one happened."""
    first, out = None, []
    for e in events:
        at = stamp(e.get("timestamp"))
        if at is None:
            continue
        first = first or at
        minute = (at - first).total_seconds() / 60
        if e.get("type") == "compaction":
            out.append((minute, "compaction", {}))
        m = e.get("message") if e.get("type") == "message" else None
        if isinstance(m, dict) and m.get("role") == "assistant":
            for b in m.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "toolCall":
                    args = b.get("arguments") if isinstance(b.get("arguments"), dict) else {}
                    out.append((minute, b.get("name"), args))
    return out


def where(path):
    return next((lib for lib in LIBS if f"/{lib}/" in path), "mytests" if "mytests" in path else "other")


def analyse_steps(steps):
    """What the tool calls of one session show about losing and finding the thread. File changes made through
    the shell (sed, cat > file) are not seen: only the `write` and `edit` tools are counted as edits."""
    seen, written, since = set(), set(), None  # since: tool calls since the last compaction
    tests, engine, libs = [], collections.Counter(), {}
    out = collections.Counter()
    to_edit, status_after = [], 0
    for minute, name, args in steps:
        if name == "compaction":
            out["compactions"] += 1
            since, waiting = 0, True
            continue
        path = str(args.get("path") or args.get("file_path") or "")
        command = str(args.get("command") or "")
        if since is not None:
            since += 1
        if name == "read":
            out["reads"] += 1
            if path in seen:
                out["rereads"] += 1
                out["rereads_within_10_calls_of_a_compaction"] += since is not None and since <= 10
            seen.add(path)
        elif name in ("write", "edit"):
            out["edits"] += 1
            if name == "write":
                out["whole_file_rewrites"] += path in written
                written.add(path)
            lib = libs.setdefault(where(path), {"edits": 0, "first_min": round(minute), "last_min": 0})
            lib["edits"] += 1
            lib["last_min"] = round(minute)
            if since is not None and waiting:
                to_edit.append(since)
                waiting = False
        elif name == "bash":
            if TEST_RUN.search(command):
                tests.append(minute)
                out["gate_runs"] += "gate.py" in command
            for sub in ENGINE.findall(command):
                engine[sub] += 1
                if since is not None and since <= 5 and sub in ("status", "next") and waiting != "told":
                    status_after += 1
                    waiting = "told" if waiting else waiting
    end = steps[-1][0] if steps else 0
    marks = [0.0] + tests + [end]
    gap = max((b - a, a) for a, b in zip(marks, marks[1:])) if steps else (0, 0)
    to_edit.sort()
    return {**{k: int(v) for k, v in out.items()}, "minutes": round(end), "test_runs": len(tests),
            "longest_minutes_without_a_test_run": round(gap[0]), "that_gap_began_at_min": round(gap[1]),
            "median_calls_from_compaction_to_next_edit": to_edit[len(to_edit) // 2] if to_edit else None,
            "libraries": libs, "engine_commands": dict(engine),
            "compactions_followed_by_status_or_next": status_after}


def item_rows(state, record):
    """One line per plan item: how it ended, how many tries, and its minutes from start to done."""
    began, ended = {}, {}
    for e in record:
        at = stamp(e.get("ts"))
        if at and e.get("event") == "item_started":
            began.setdefault(e.get("ref"), at)
        if at and e.get("event") in ("item_done", "item_failed", "item_unverified"):
            ended[e.get("ref")] = at
    rows = []
    for it in state.get("items", []):
        i = it.get("id")
        took = round((ended[i] - began[i]).total_seconds() / 60) if i in began and i in ended else None
        rows.append(f"{i} {it.get('status')} tries={it.get('tries')} min={took} files={len(it.get('files') or [])} "
                    f"| {str(it.get('title'))[:70]}" + (f" | FOUND: {it['found'][:120]}" if it.get("found") else ""))
    return rows


def failures(trial):
    """{library: {test id: first line of its failure}} from the grader's reports."""
    out = {}
    for lib in LIBS:
        path = os.path.join(trial, "verifier", f"junit_{lib}.xml")
        if not os.path.isfile(path):
            continue
        out[lib] = {}
        for case in xml.etree.ElementTree.parse(path).iter("testcase"):
            bad = next((c for c in case if c.tag in ("failure", "error")), None)
            if bad is not None:
                text = (bad.get("message") or bad.text or "").strip().splitlines()
                out[lib][f"{case.get('classname')}::{case.get('name')}"] = text[0][:160] if text else ""
    return out


def failure_kinds(fails):
    """What kind of failure each is: the exception's name, and for a missing private attribute its name. A test
    that fails on a private name the documentation never gives measures recall, not the work."""
    kinds, private = collections.Counter(), collections.Counter()
    for why in fails.values():
        m = re.match(r"(?:[\w.]+\.)?(\w+(?:Error|Exception|Failed))\b", why)
        kinds[m.group(1) if m else "other"] += 1
        p = re.search(r"has no attribute '(_\w+)'", why)
        if p:
            private[p.group(1)] += 1
    return dict(kinds.most_common(6)), dict(private.most_common(8))


def by_file(ids):
    return dict(collections.Counter(i.split("::")[0].split(".")[-1] for i in ids).most_common(6))


def compare(a, b):
    """Per library: the tests only one of two runs failed, by test file, and the ones both failed."""
    lines = [f"== compare {os.path.basename(a)} (A) with {os.path.basename(b)} (B)"]
    fa, fb = failures(latest_trial(a) or ""), failures(latest_trial(b) or "")
    for lib in LIBS:
        if lib not in fa or lib not in fb:
            lines.append(f"   {lib}: not graded in both")
            continue
        only_a, only_b, both = set(fa[lib]) - set(fb[lib]), set(fb[lib]) - set(fa[lib]), set(fa[lib]) & set(fb[lib])
        same = sum(1 for t in both if fa[lib][t] == fb[lib][t])
        lines.append(f"   {lib}: only A failed {len(only_a)} {by_file(only_a)}; only B failed {len(only_b)} "
                     f"{by_file(only_b)}; both {len(both)} ({same} with the same first line) {by_file(both)}")
    return "\n".join(lines)


def latest_trial(run_dir):
    trials = sorted(glob.glob(os.path.join(run_dir, "*", "*__*", "")))
    return trials[-1] if trials else None


def analyse_run(run_dir):
    lines = [summary(run_dir)]
    trial = latest_trial(run_dir)
    if not trial:
        return lines[0]
    for path in sorted(glob.glob(os.path.join(trial, "agent", "pi", "sessions", "*.jsonl"))):
        steps = session_steps(read_jsonl(path))
        got = analyse_steps(steps)
        libs = got.pop("libraries")
        lines.append("   session: " + json.dumps(got))
        lines.append("   compactions at min: " + " ".join(str(round(m)) for m, n, _ in steps if n == "compaction"))
        lines.append("   edits by place (count, first to last min): " + "; ".join(
            f"{k} {v['edits']} ({v['first_min']}-{v['last_min']})" for k, v in sorted(libs.items())))
    for lib, fails in failures(trial).items():
        kinds, private = failure_kinds(fails)
        lines.append(f"   {lib} failures {len(fails)}: {kinds}" + (f"; private names missing: {private}" if private else ""))
    for state, record in saved_tasks(trial):
        lines.append(f"   plan: {len(state.get('requirements') or [])} requirements, mode {state.get('mode')}")
        lines += ["     item " + row for row in item_rows(state, record)]
    return "\n".join(lines)


def cmd_analyze(a):
    home = os.path.abspath(os.path.expanduser(a.home))
    runs = a.runs or sorted(glob.glob(os.path.join(home, "runs", "*")))
    if not runs:
        sys.exit(f"no run under {home}/runs yet")
    print("\n".join(analyse_run(r) for r in runs))
    pair = [next((r for r in reversed(runs) if os.path.basename(r).startswith(arm)), None) for arm in ("bare", "skill")]
    for other in ("fresh",):
        last = next((r for r in reversed(runs) if os.path.basename(r).startswith(other)), None)
        if pair[0] and last:
            print(compare(pair[0], last))
    if all(pair):
        print(compare(*pair))
    bares = [r for r in runs if os.path.basename(r).startswith("bare")]
    if len(bares) > 1:  # two runs of the same arm: how much one arm differs from itself
        print(compare(bares[-2], bares[-1]))
    return 0


def cmd_summary(a):
    home = os.path.abspath(os.path.expanduser(a.home))
    runs = [a.run] if a.run else sorted(glob.glob(os.path.join(home, "runs", "*")))
    if not runs:
        sys.exit(f"no run under {home}/runs yet")
    print("\n".join(summary(r) for r in runs))
    return 0


def cmd_check(a):
    events = [{"type": "session"}, {"type": "compaction", "summary": "s"},
              {"type": "message", "message": {"role": "assistant", "content": [{"type": "toolCall"}, {"type": "text"}]}},
              {"type": "message", "message": {"role": "toolResult"}}, {"type": "compaction"}]
    assert session_counts(events) == {"turns": 1, "tool_calls": 1, "compactions": 2}
    state = {"status": "complete", "runs": [1, 2], "items": [{"status": "done", "found": "f"}, {"status": "dropped"},
                                                               {"status": "failed"}]}
    got = engine_counts(state, [{"event": "plan_changed"}, {"event": "item_done"}])
    assert got == {"items": 2, "done": 1, "status": "complete", "runs": 2, "plan_changes": 1, "found": ["f"]}, got
    assert minutes({"started_at": "2026-01-01T00:00:00Z", "finished_at": "2026-01-01T00:30:00Z"}) == 30.0
    t0 = "2026-01-01T00:%02d:00Z"
    call = lambda n, name, **args: {"type": "message", "timestamp": t0 % n, "message": {  # noqa: E731
        "role": "assistant", "content": [{"type": "toolCall", "name": name, "arguments": args}]}}
    lib = "/app/libs/tinydb/tinydb/table.py"
    log = [call(0, "read", path=lib), call(1, "write", path=lib, content=""), call(2, "bash", command="pytest -q"),
           {"type": "compaction", "timestamp": t0 % 20},
           call(21, "bash", command="python3 x/decompose.py status --task t"), call(22, "read", path=lib),
           call(23, "write", path=lib, content=""), call(30, "bash", command="python /app/gate.py")]
    got = analyse_steps(session_steps(log))
    want = {"compactions": 1, "reads": 2, "rereads": 1, "rereads_within_10_calls_of_a_compaction": 1, "edits": 2,
            "whole_file_rewrites": 1, "gate_runs": 1, "minutes": 30, "test_runs": 2,
            "longest_minutes_without_a_test_run": 28, "that_gap_began_at_min": 2,
            "median_calls_from_compaction_to_next_edit": 3, "engine_commands": {"status": 1},
            "compactions_followed_by_status_or_next": 1,
            "libraries": {"tinydb": {"edits": 2, "first_min": 1, "last_min": 23}}}
    assert got == want, got
    rows = item_rows({"items": [{"id": "1", "status": "done", "tries": 0, "title": "A", "files": ["a"], "found": "x"}]},
                     [{"ts": "2026-01-01T00:00:00+00:00", "event": "item_started", "ref": "1"},
                      {"ts": "2026-01-01T00:07:00+00:00", "event": "item_done", "ref": "1"}])
    assert rows == ["1 done tries=0 min=7 files=1 | A | FOUND: x"], rows
    assert failure_kinds({"a": "AttributeError: 'T' object has no attribute '_query_cache'", "b": "assert 1 == 2"}) \
        == ({"AttributeError": 1, "other": 1}, {"_query_cache": 1})
    print("self-check: the summary and analysis counts hold")
    missing = lacking()
    print("\n".join(missing) if missing else "git, docker and uvx are here")
    return 1 if missing else 0


# ------------------------------------------------------------------ a stand-in model

class Mock(http.server.BaseHTTPRequestHandler):
    """An OpenAI-style chat endpoint that plays one fixed script: a first shell call that tries the executor
    script and lists the skill folder, then a closing line. It proves the harness, not a model."""

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.reply({"object": "list", "data": [{"id": "mock", "object": "model"}]})

    def reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        req = json.loads(raw or b"{}")
        msgs = req.get("messages") or []
        last_user = next((json.dumps(m.get("content")) for m in reversed(msgs) if m.get("role") == "user"), "")
        shell = next((t["function"]["name"] for t in req.get("tools") or []
                      if t.get("function", {}).get("name") in ("bash", "shell")), None)
        delta, why = {"role": "assistant", "content": "mock: finished"}, "stop"
        if "BENCH-PING" in last_user:
            delta["content"] = "mock executor: pong"
        elif shell and not any(m.get("role") == "tool" for m in msgs):
            command = f"ls {SKILL_HOME}; sh {SKILL_HOME}/bench-exec.sh BENCH-PING"
            delta, why = {"role": "assistant", "content": None, "tool_calls": [{
                "index": 0, "id": "call_1", "type": "function",
                "function": {"name": shell, "arguments": json.dumps({"command": command})}}]}, "tool_calls"
        usage = {"prompt_tokens": len(raw) // 4, "completion_tokens": 20, "total_tokens": len(raw) // 4 + 20}
        base = {"id": "mock-1", "created": 0, "model": req.get("model", "mock")}
        if not req.get("stream"):
            return self.reply({**base, "object": "chat.completion", "usage": usage,
                               "choices": [{"index": 0, "message": delta, "finish_reason": why}]})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        chunk = {**base, "object": "chat.completion.chunk"}
        for part in ({**chunk, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
                     {**chunk, "choices": [{"index": 0, "delta": {}, "finish_reason": why}]},
                     {**chunk, "choices": [], "usage": usage}):
            self.wfile.write(b"data: " + json.dumps(part).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")


def cmd_mock(a):
    print(f"stand-in model on port {a.port}; give `run` --base-url http://<this machine's address>:{a.port}/v1 "
          "--model mock", flush=True)
    http.server.ThreadingHTTPServer(("0.0.0.0", a.port), Mock).serve_forever()


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--home", default="~/ad-bench", help="where Harbor, the benchmark and the runs go (default ~/ad-bench)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="what this machine lacks, and a self-check of the summary").set_defaults(fn=cmd_check)
    m = sub.add_parser("mock", help="a stand-in model, to try the harness without a real one")
    m.add_argument("--port", type=int, default=8765)
    m.set_defaults(fn=cmd_mock)
    r = sub.add_parser("run", help="one run of the task")
    r.add_argument("arm", choices=ARMS, help="bare: no skill; skill: the agent does the items itself; "
                                             "fresh: each item goes to a fresh agent")
    r.add_argument("--base-url", required=True, help="the model's OpenAI-style endpoint, as a container reaches it")
    r.add_argument("--model", required=True, help="the model name the endpoint expects")
    r.add_argument("--context", type=int, required=True, help="the context window the model is loaded with, in tokens")
    r.add_argument("--max-output", type=int, help="the most tokens of one reply, when the server sets a limit")
    r.add_argument("--pi", default="latest", help="the Pi version to run (default latest); give yours to match it")
    r.add_argument("--hours", type=float, default=5.0, help="time limit for the agent (default 5, as in the benchmark)")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("summary", help="the summary of every run, or of one run folder")
    s.add_argument("run", nargs="?")
    s.set_defaults(fn=cmd_summary)
    z = sub.add_parser("analyze", help="what the logs of each run show beyond its score, to copy back")
    z.add_argument("runs", nargs="*", help="run folders (default: every run)")
    z.set_defaults(fn=cmd_analyze)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
