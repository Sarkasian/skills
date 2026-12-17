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
  python3 bench.py curve                      grade the copies taken during each run: the score over time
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
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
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
# Every shell call of the agent has a time limit when the model gives none: Pi's default is none, and one
# `grep -r /` or one hung command then uses up the run (2026-12-16). Harbor points Pi at this folder.
COPY bash-default-timeout.js /tmp/harbor-pi-agent/extensions/bash-default-timeout.js
SHELL ["/bin/bash", "-c"]
RUN curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.2/install.sh | env -u NODE_VERSION bash \\
    && . "$HOME/.nvm/nvm.sh" && nvm install 22 && nvm alias default 22 \\
    && npm install -g --ignore-scripts @earendil-works/pi-coding-agent@{pi} && pi --version
"""
BASH_TIMEOUT_JS = """// Written by bench.py. A shell call without a time limit gets one.
export default function (pi) {{
  pi.on("tool_call", (event) => {{
    if (event.toolName === "bash" && event.input && !(event.input.timeout > 0)) event.input.timeout = {seconds};
  }});
}}
"""
SESSIONS = "/logs/agent/pi/sessions"  # where Harbor has Pi write its session log, inside the container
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


def fetch(home, pins=None):
    """Harbor and LHTB (or the repositories in `pins`) at their pinned commits, under `home`."""
    for name, (url, sha) in (pins or PINS).items():
        dest = os.path.join(home, name)
        if not os.path.isdir(os.path.join(dest, ".git")):
            sh("git", "clone", "--quiet", url, dest)
        if subprocess.run(["git", "rev-parse", "HEAD"], cwd=dest, capture_output=True, text=True).stdout.strip() != sha:
            sh("git", "fetch", "--quiet", "origin", cwd=dest)
            sh("git", "checkout", "--quiet", sha, cwd=dest)


def build_image(home, pi, bash_timeout):
    """The task's image with Pi in it; built once per Pi version and shell time limit."""
    text = DOCKERFILE.format(base=BASE_IMAGE, pi=pi)
    extension = BASH_TIMEOUT_JS.format(seconds=int(bash_timeout))
    tag = (f"ad-bench-commit0-pi:{re.sub(r'[^A-Za-z0-9_.-]', '-', pi)}-"
           f"{hashlib.sha256((text + extension).encode()).hexdigest()[:8]}")
    if subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode != 0:
        folder = os.path.join(home, "image")
        os.makedirs(folder, exist_ok=True)
        for name, body in (("Dockerfile", text), ("bash-default-timeout.js", extension)):
            with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(body)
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


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def docker_out(*args, timeout=60):
    r = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)
    return r.stdout if r.returncode == 0 else None


def environment(a, image, cmd):
    """What the run ran on, so that two runs can be told apart later: this checkout, the skill's files, Docker,
    the machine, and what the model endpoint says it serves."""
    def git(*args):
        r = subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None
    digest = hashlib.sha256()
    for folder, _, files in sorted(os.walk(SKILL)):
        for name in sorted(f for f in files if not f.endswith(".pyc")):
            digest.update(name.encode() + open(os.path.join(folder, name), "rb").read())
    try:  # one request, before the run starts; the key is sent when the shell has one and is never stored
        req = urllib.request.Request(a.base_url.rstrip("/") + "/models")
        if os.environ.get("OPENAI_API_KEY"):
            req.add_header("Authorization", "Bearer " + os.environ["OPENAI_API_KEY"])
        t = time.monotonic()
        models = urllib.request.urlopen(req, timeout=10).read(4000).decode("utf-8", "replace")
        endpoint = {"models_ms": round((time.monotonic() - t) * 1000), "models": models[:1500]}
    except Exception as e:  # noqa: BLE001  a sensor never stops a run
        endpoint = {"error": f"{type(e).__name__}: {e}"[:200]}
    return {"started_at": now(), "commit": git("rev-parse", "--short", "HEAD"),
            "uncommitted": bool(git("status", "--porcelain", "--", HERE, SKILL)),
            "bench_sha": hashlib.sha256(open(os.path.abspath(__file__), "rb").read()).hexdigest()[:12],
            "skill_sha": digest.hexdigest()[:12], "image": image,
            "docker": (docker_out("version", "--format", "{{.Server.Version}}") or "").strip(),
            "host": f"{platform.platform()}, {os.cpu_count()} cpus", "endpoint": endpoint,
            "max_output": a.max_output, "snap_minutes": a.snap_minutes, "command": cmd}


SNAP = ("/app/libs", "/app/mytests", "/app/.atomic-decompose")


def stalled(cid, top, stale_minutes):
    """Minutes since the agent last wrote its session log, when that is `stale_minutes` or more and Pi is still
    running (so the grading afterwards is never taken for a stall); else None."""
    if not stale_minutes or "--mode json" not in (top or ""):
        return None
    got = (docker_out("exec", cid, "sh", "-c", f"stat -c %Y {SESSIONS}/*.jsonl 2>/dev/null | sort -n | tail -1; date +%s")
           or "").split()
    age = (int(got[1]) - int(got[0])) / 60 if len(got) == 2 else 0
    return round(age, 1) if age >= stale_minutes else None


def keep_stalled(cid, folder):
    """What a stalled container was doing, kept before it is stopped: afterwards it is gone."""
    dest = os.path.join(folder, "stalled")
    os.makedirs(dest, exist_ok=True)
    for name, args in (("processes.txt", ("top", cid, "-eo", "pid,ppid,stat,etimes,args")),
                       ("session-tail.jsonl", ("exec", cid, "sh", "-c", f"tail -c 65536 $(ls -t {SESSIONS}/*.jsonl | head -1)"))):
        with open(os.path.join(dest, name), "w", encoding="utf-8") as f:
            f.write(docker_out(*args) or "")
    for src in SNAP:
        subprocess.run(["docker", "cp", f"{cid}:{src}", dest], capture_output=True, timeout=300)


def watch(out, image, stop, snap_minutes, stale_minutes=0, flags=None):
    """Sensors beside a run, from outside the container, so the agent sees none of it and nothing it does is
    changed. Every half minute: the container's CPU, memory and process count, and each process older than two
    minutes (a hang shows as one process growing old). Every `snap_minutes`: a copy of the libraries, the
    agent's tests and the skill's task folder, graded afterwards by `curve`. A failure here is written to
    sensors/errors.log and never stops the run.

    The one thing it does to a run: when the agent has written nothing to its session log for `stale_minutes`
    while Pi is still running, the state is kept under sensors/stalled/ and the container is stopped, so a
    stall costs that long and not the rest of the time limit. The run is then marked as not counted."""
    folder = os.path.join(out, "sensors")
    os.makedirs(folder, exist_ok=True)
    began, due, n = None, 0.0, 0
    while not stop.wait(30 if snap_minutes >= 1 else 2):
        try:
            ids = (docker_out("ps", "-q", "--filter", f"ancestor={image}") or "").split()
            if not ids:
                continue
            began = began or time.monotonic()
            minute = (time.monotonic() - began) / 60
            row = {"at": now()}
            stats = docker_out("stats", "--no-stream", "--format", "{{json .}}", ids[0])
            if stats and stats.strip():
                got = json.loads(stats.splitlines()[0])
                row.update({"cpu": got.get("CPUPerc"), "mem": got.get("MemUsage"), "pids": got.get("PIDs")})
            top = docker_out("top", ids[0], "-eo", "pid,etimes,args")
            old = []
            for line in (top or "").splitlines()[1:]:
                part = line.split(None, 2)
                if len(part) == 3 and part[1].isdigit() and int(part[1]) >= 120:
                    old.append([int(part[1]), part[2][:140]])
            row["old"] = sorted(old, reverse=True)[:8]
            with open(os.path.join(folder, "samples.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
            age = stalled(ids[0], top, stale_minutes)
            if age is not None and flags is not None and not flags.get("stalled"):
                flags["stalled"] = (f"stopped at minute {minute:.0f}: the agent wrote nothing for {age} minutes "
                                    f"(its state is in sensors/stalled/)")
                keep_stalled(ids[0], folder)
                subprocess.run(["docker", "kill", ids[0]], capture_output=True, timeout=60)
                continue
            if minute >= due:
                dest = os.path.join(folder, f"snap-{n:03d}")
                os.makedirs(dest, exist_ok=True)
                for src in SNAP:  # a folder that is not there yet fails, and is left out
                    subprocess.run(["docker", "cp", f"{ids[0]}:{src}", dest], capture_output=True, timeout=300)
                with open(os.path.join(dest, "at.json"), "w", encoding="utf-8") as f:
                    json.dump({"at": now()}, f)
                n, due = n + 1, minute + snap_minutes
        except Exception as e:  # noqa: BLE001
            with open(os.path.join(folder, "errors.log"), "a", encoding="utf-8") as f:
                f.write(f"{now()} {type(e).__name__}: {e}\n")


def cmd_run(a):
    """The arms in the order given. The chain stops at the first run that does not count, so that a dead model
    server or a stall does not use up the hours of the arms after it."""
    for arm in a.arm:
        out = run_arm(a, arm)
        why = not_counted(out)
        if why:
            left = a.arm[a.arm.index(arm) + 1:]
            print(f"{os.path.basename(out)} does not count: {why}" + (f"; not started: {' '.join(left)}" if left else ""))
            return 1
    return 0


def run_arm(a, arm):
    home = os.path.abspath(os.path.expanduser(a.home))
    if arm == "fresh" and not os.path.isdir(os.path.join(SKILL, "scripts", "ad")):
        sys.exit("the `fresh` arm is for skill 0.7.5, which hands items to executors; this checkout's skill "
                 f"({skill_version()}) does not. Run `skill`, or check out the tag atomic-decompose-v0.7.5")
    os.makedirs(home, exist_ok=True)
    missing = lacking()
    if missing:
        sys.exit("cannot run: " + "; ".join(missing))
    fetch(home)
    image = build_image(home, a.pi, a.bash_timeout)
    task = build_task(home, arm, a.hours, image)
    out = os.path.join(home, "runs", f"{arm}-{datetime.datetime.now():%Y%m%d-%H%M%S}")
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
    if arm != "bare":
        cmd += ["--skill", build_skill(home, arm, a.model), "--artifact", "/app/.atomic-decompose"]
    env = dict(os.environ)
    env.setdefault("OPENAI_API_KEY", "none")  # Pi wants a key variable even when the endpoint asks for none
    os.makedirs(out)
    version = docker_out("run", "--rm", "--network", "none", "--entrypoint", "bash", image, "-c",
                         ". ~/.nvm/nvm.sh >/dev/null; pi --version", timeout=120)
    record = {"arm": arm, "model": a.model, "context": a.context, "hours": a.hours, "pi": a.pi,
              "pi_version": ((version or "").strip().splitlines() or [None])[-1], "bash_timeout": a.bash_timeout,
              "stale_minutes": a.stale_minutes,
              "skill_version": skill_version() if arm != "bare" else None, **environment(a, image, cmd)}

    def save():
        with open(os.path.join(out, "bench.json"), "w", encoding="utf-8") as f:
            json.dump(record, f)
    save()
    print(f"run folder: {out}\nthis takes up to {a.hours} hours, plus grading; leave it running", flush=True)
    stop, flags = threading.Event(), {}
    sensors = threading.Thread(target=watch, args=(out, image, stop, a.snap_minutes, a.stale_minutes, flags), daemon=True)
    sensors.start()
    try:
        code = subprocess.run(cmd, env=env).returncode
    finally:
        stop.set()
        sensors.join(timeout=330)
        record.update({"finished_at": now(), "exit_code": locals().get("code"), "stalled": flags.get("stalled")})
        save()
    print(summary(out))
    return out


def run_folders(home, given=None):
    """The run folders: a folder under runs/ counts when `run` wrote its bench.json there (logs and other
    folders that tools leave beside the runs do not)."""
    return list(given) if given else [r for r in sorted(glob.glob(os.path.join(home, "runs", "*")))
                                      if os.path.isfile(os.path.join(r, "bench.json"))]


def not_counted(run_dir):
    """Why a run is left out of every comparison, or None. A run that reached its time limit counts: that is
    how the benchmark ends a run. One that stalled, crashed or was stopped by hand has a score that says
    nothing about the arm."""
    try:
        rec = json.load(open(os.path.join(run_dir, "bench.json"), encoding="utf-8"))
    except (OSError, ValueError):
        rec = {}
    if rec.get("stalled"):
        return rec["stalled"]
    trial = latest_trial(run_dir)
    try:
        res = json.load(open(os.path.join(trial or run_dir, "result.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return "it has no result: it did not start, or was stopped from outside"
    exc = res.get("exception_info") or {}
    kind = str(exc.get("exception_type") or "")
    if exc and kind != "AgentTimeoutError":
        return f"it ended on {kind or 'an error'}"
    return None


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
    if isinstance(state.get("nodes"), dict):  # 0.8 and later: nodes and a log
        count = collections.Counter(n.get("state") for n in state["nodes"].values())
        events = collections.Counter(e.get("event") for e in record)
        return {"nodes": len(state["nodes"]), **{k: v for k, v in count.items() if k},
                "first_plan": next((e.get("nodes") for e in record if e.get("event") == "started"), None),
                "failed_checks": events["check_failed"] + events["node_failed"], "plan_changes": events["plan_changed"],
                "plan_stands": events["plan_stands"], "reports": events["report"],
                "responses_that_reported": sum(1 for e in record if e.get("event") == "node_done" and e.get("reported"))}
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
        rec = json.load(open(os.path.join(run_dir, "bench.json"), encoding="utf-8"))
        rec.pop("command", None)
        if isinstance(rec.get("endpoint"), dict) and "models" in rec["endpoint"]:
            rec["endpoint"]["models"] = re.findall(r'"id"\s*:\s*"([^"]+)"', rec["endpoint"]["models"])[:5]
        lines.append("   " + json.dumps(rec))
    except (OSError, ValueError):
        pass
    why = not_counted(run_dir)
    if why:
        lines.append(f"   NOT COUNTED: {why}")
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
            rec = next((p for p in (os.path.join(folder, "log.jsonl"), os.path.join(folder, "record.jsonl"))
                        if os.path.isfile(p)), "")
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
    if isinstance(state.get("nodes"), dict):  # 0.8 and later
        for e in record:
            at = stamp(e.get("ts"))
            if at and e.get("event") == "node_handed":
                began.setdefault(e.get("node"), at)
            if at and e.get("event") in ("node_done", "node_failed"):
                ended[e.get("node")] = at
        titles = {n.get("id"): n for n in (state.get("plan") or {}).get("nodes") or []}
        return [f"{i} {n.get('state')} tries={n.get('tries')} "
                f"min={round((ended[i] - began[i]).total_seconds() / 60) if i in began and i in ended else None} "
                f"check={'command' if titles.get(i, {}).get('check_cmd') else 'points'} "
                f"| {str(titles.get(i, {}).get('title'))[:70]}" + (f" | REPORTED: {sorted(n['reported'])}" if n.get("reported") else "")
                for i, n in state["nodes"].items()]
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


def results(folder):
    """{"<library>::<test id>": passed?} from the grader's reports in one folder. A skipped test is not passed."""
    out = {}
    for lib in LIBS:
        path = os.path.join(folder, f"junit_{lib}.xml")
        if not os.path.isfile(path):
            continue
        try:
            cases = list(xml.etree.ElementTree.parse(path).iter("testcase"))
        except xml.etree.ElementTree.ParseError:
            continue
        for case in cases:
            out[f"{lib}::{case.get('classname')}::{case.get('name')}"] = not any(
                c.tag in ("failure", "error", "skipped") for c in case)
    return out


def by_test_file(res):
    """{library: "file passed/total, ..."}: where in each library the passes are."""
    count = collections.defaultdict(lambda: [0, 0])
    for key, ok in res.items():
        lib, cls = key.split("::")[:2]
        tally = count[(lib, next((part for part in cls.split(".") if part.startswith("test_")), cls))]
        tally[0] += ok
        tally[1] += 1
    out = collections.defaultdict(list)
    for (lib, name), (ok, total) in sorted(count.items()):
        out[lib].append(f"{name} {ok}/{total}")
    return {lib: ", ".join(v) for lib, v in out.items()}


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


# ------------------------------------------------------------------ the session's sensors

def texts(message):
    return "".join(b.get("text", "") for b in message.get("content") or [] if isinstance(b, dict) and b.get("type") == "text")


def thin(rows, most):
    """At most `most` of the rows, evenly spread, the last one kept."""
    if len(rows) <= most:
        return rows
    step = len(rows) / most
    return [rows[int(i * step)] for i in range(most - 1)] + [rows[-1]]


def session_sensors(events):
    """Everything one Pi session file can tell beyond its tool calls: how full the context was over time, where
    the time went (model, tools, which library), the agent's own test results over time, errors, the slowest
    commands, the longest silence, and for a skill run every engine command with its minute, every engine error
    and every file of the skill that was read."""
    first = last = None
    ctx, own, engine, skill_reads, slow, gaps = [], [], [], [], [], []
    stops, tool_errors, engine_errors, programs, place_min = (collections.Counter() for _ in range(5))
    calls, model_ms, tool_ms, out_tokens, first_edit, final, prev, place = {}, 0, 0, 0, None, "", None, "other"
    compaction = None
    for e in events:
        at = stamp(e.get("timestamp"))
        if at is None:
            continue
        first = first or at
        minute = (at - first).total_seconds() / 60
        if last is not None:
            gaps.append(((at - last).total_seconds() / 60, round((last - first).total_seconds() / 60)))
            place_min[place] += (at - last).total_seconds() / 60
        last = at
        if e.get("type") == "compaction" and compaction is None:
            compaction = {k: v for k, v in e.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        m = e.get("message") if e.get("type") == "message" else None
        if not isinstance(m, dict):
            continue
        if m.get("role") == "assistant":
            use = m.get("usage") or {}
            ctx.append((minute, (use.get("input") or 0) + (use.get("cacheRead") or 0)))
            out_tokens += use.get("output") or 0
            model_ms += m.get("durationMs") or 0
            stops[str(m.get("stopReason"))] += 1
            final = texts(m) or final
            for b in m.get("content") or []:
                if not (isinstance(b, dict) and b.get("type") == "toolCall"):
                    continue
                args = b.get("arguments") if isinstance(b.get("arguments"), dict) else {}
                path, command = str(args.get("path") or args.get("file_path") or ""), str(args.get("command") or "")
                calls[b.get("id")] = (minute, b.get("name"), command or path)
                spot = where(path) if path else next((lib for lib in LIBS if lib in command), None)
                place = spot if spot and spot != "other" else ("skill" if "atomic-decompose" in path + command else place)
                if b.get("name") in ("write", "edit") and first_edit is None:
                    first_edit = round(minute)
                if b.get("name") == "read" and "atomic-decompose" in path and path.endswith(".md"):
                    skill_reads.append(f"{round(minute)}:{os.path.basename(path)}")
                if b.get("name") == "bash":
                    word = re.match(r"\s*(?:cd\s+\S+\s*(?:&&|;)\s*)?(?:timeout\s+\S+\s+)?([\w./-]+)", command)
                    programs[os.path.basename(word.group(1)) if word else "?"] += 1
                    engine += [f"{round(minute)}:{sub}" for sub in ENGINE.findall(command)]
        elif m.get("role") == "toolResult":
            ms, text = m.get("durationMs") or 0, texts(m)
            tool_ms += ms
            began, name, what = calls.get(m.get("toolCallId"), (minute, m.get("toolName"), ""))
            tool_errors[str(name)] += bool(m.get("isError"))
            slow.append((round(ms / 60000, 1), round(began), " ".join(what.split())[:90]))
            for code in re.findall(r"ERROR \[(\w+)\]", text):
                engine_errors[code] += 1
            if name == "bash" and TEST_RUN.search(what):
                ok, bad = re.findall(r"(\d+) passed", text), re.findall(r"(\d+) (?:failed|error)", text)
                if ok or bad:
                    own.append(f"{round(began)}:{ok[-1] if ok else 0}/{sum(int(x) for x in bad[-2:]) if bad else 0}")
    total = (last - first).total_seconds() / 60 if first else 0
    peaks = collections.defaultdict(int)
    for minute, tokens in ctx:
        peaks[int(minute // 10)] = max(peaks[int(minute // 10)], tokens)
    gap = max(gaps) if gaps else (0, 0)
    return {
        "minutes": round(total), "model_min": round(model_ms / 60000), "tool_min": round(tool_ms / 60000),
        "out_tokens": out_tokens, "out_tokens_per_s": round(out_tokens / (model_ms / 1000), 1) if model_ms else None,
        "stop_reasons": dict(stops), "tool_errors": {k: v for k, v in tool_errors.items() if v},
        "first_edit_min": first_edit, "longest_silence_min": round(gap[0]), "silence_began_at_min": gap[1],
        "context_max": max((t for _, t in ctx), default=0),
        "context_peak_per_10_min": " ".join(str(round(peaks[i] / 1000)) for i in range(max(peaks, default=-1) + 1)),
        "minutes_by_place": {k: round(v) for k, v in place_min.most_common()},
        "programs": dict(programs.most_common(10)),
        "slowest_commands": [f"{m} min at {at}: {what}" for m, at, what in sorted(slow, reverse=True)[:5]],
        "own_tests_min:passed/failed": " ".join(thin(own, 40)),
        "engine_commands_min:name": " ".join(thin(engine, 150)), "engine_errors": dict(engine_errors),
        "skill_files_read_min:name": " ".join(skill_reads[:40]), "first_compaction": compaction,
        "last_words": " ".join(final.split())[:300]}


def sample_sensors(run_dir):
    """What the half-minute samples of the container show: its peaks, and the process that lived longest."""
    path = os.path.join(run_dir, "sensors", "samples.jsonl")
    if not os.path.isfile(path):
        return None
    rows = read_jsonl(path)
    number = lambda text: float(re.match(r"[\d.]+", str(text) or "0").group(0)) if re.match(r"[\d.]+", str(text)) else 0  # noqa: E731
    old = [(sec, what) for r in rows for sec, what in r.get("old") or []
           if not re.search(r"harbor-pi-agent|\bnode\b|\bpi\b|sleep infinity|tail -f", what)]
    oldest = max(old, default=None)
    errors = os.path.join(run_dir, "sensors", "errors.log")
    return {"samples": len(rows), "cpu_max_pct": max((number(r.get("cpu")) for r in rows), default=0),
            "mem_max": max((str(r.get("mem")).split("/")[0].strip() for r in rows), key=number, default=None),
            "pids_max": max((int(number(r.get("pids"))) for r in rows), default=0),
            "oldest_process": f"{round(oldest[0] / 60)} min: {oldest[1][:110]}" if oldest else None,
            "sensor_errors": sum(1 for _ in open(errors, encoding="utf-8")) if os.path.isfile(errors) else 0}


# ------------------------------------------------------------------ curve: the score over time

def libs_state(libs):
    """(a hash of every .py file outside tests, how many `raise NotImplementedError` are left) for one copy."""
    digest, stubs = hashlib.sha256(), 0
    for folder, dirs, files in sorted(os.walk(libs)):
        dirs[:] = sorted(d for d in dirs if d not in ("tests", "__pycache__", ".git", "docs"))
        for name in sorted(f for f in files if f.endswith(".py")):
            data = open(os.path.join(folder, name), "rb").read()
            digest.update(os.path.relpath(os.path.join(folder, name), libs).encode() + data)
            stubs += data.count(b"raise NotImplementedError")
    return digest.hexdigest()[:16], stubs


def grade(image, libs, dest):
    """Run the task's own grader on one copy of /app/libs, in a container with no network. Its reports go to
    `dest`. The copy is mounted read-only; the grader works on a copy of it inside the container."""
    name = f"ad-bench-grade-{os.getpid()}-{int(time.time() * 1000)}"
    try:
        subprocess.run(["docker", "run", "--name", name, "--network", "none", "--cpus", "2", "--memory", "4g",
                        "-v", f"{os.path.abspath(libs)}:/snap:ro", image, "bash", "-c",
                        "cp -R /snap/. /app/libs/ && bash /tests/test.sh"], capture_output=True, timeout=1500)
        os.makedirs(dest, exist_ok=True)
        subprocess.run(["docker", "cp", f"{name}:/logs/verifier/.", dest], capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        pass
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)


def own_tests_on_reference(home, mytests):
    """The last line of pytest for the agent's own tests run against the reference libraries. A test that fails
    here is a wrong test: the agent checked its work against something the real library does not do."""
    gold = os.path.join(home, "LHTB", "tasks", TASK, "solution", "original")
    script = ("cp /gold/tinydb/*.py /app/libs/tinydb/tinydb/ && cp /gold/sortedcontainers/*.py "
              "/app/libs/sortedcontainers/sortedcontainers/ && cp /gold/cachetools/*.py /app/libs/cachetools/src/cachetools/ "
              "&& rm -rf /app/mytests && cp -R /mine /app/mytests && cd /app && "
              "PYTHONPATH=/app/libs/tinydb:/app/libs/sortedcontainers:/app/libs/cachetools/src timeout 900 python -m pytest "
              "/app/mytests -q -p no:cacheprovider -o addopts= --timeout=30 --timeout-method=signal --tb=no 2>&1 | tail -1")
    try:
        r = subprocess.run(["docker", "run", "--rm", "--network", "none", "--cpus", "2", "--memory", "4g",
                            "-v", f"{gold}:/gold:ro", "-v", f"{os.path.abspath(mytests)}:/mine:ro", BASE_IMAGE,
                            "bash", "-c", script], capture_output=True, text=True, timeout=1200)
        return r.stdout.strip()[-200:] or r.stderr.strip()[-200:]
    except subprocess.TimeoutExpired:
        return "timed out"


def curve(home, run_dir, again=False):
    """Grade every copy the watcher took of one run, and the final state, with the hidden tests. No model runs.
    Saved as sensors/curve.json; a copy whose code is the same as the one before is not graded again."""
    saved = os.path.join(run_dir, "sensors", "curve.json")
    if os.path.isfile(saved) and not again:
        return json.load(open(saved, encoding="utf-8"))
    trial = latest_trial(run_dir)
    snaps = [(d, os.path.join(d, "libs")) for d in sorted(glob.glob(os.path.join(run_dir, "sensors", "snap-*")))]
    snaps = [(d, libs) for d, libs in snaps if os.path.isdir(libs)]
    if not snaps:
        return None
    tests = os.path.join(home, "LHTB", "tasks", TASK, "tests")
    image = f"ad-bench-grader:{PINS['LHTB'][1][:8]}"
    if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode != 0:
        sh("docker", "build", "--quiet", "-t", image, tests)
    try:
        res = json.load(open(os.path.join(trial, "result.json"), encoding="utf-8"))
        start = stamp((res.get("agent_execution") or {}).get("started_at"))
    except (OSError, ValueError, TypeError):
        start = None
    points, before, last_hash, last_res = [], {}, None, {}
    for i, (folder, libs) in enumerate(snaps):
        at = stamp(json.load(open(os.path.join(folder, "at.json"), encoding="utf-8"))["at"])
        start = start or at
        key, stubs = libs_state(libs)
        if key != last_hash:
            print(f"grading copy {i + 1} of {len(snaps)} of {os.path.basename(run_dir)}", file=sys.stderr, flush=True)
            grade(image, libs, os.path.join(folder, "verifier"))
            last_res, last_hash = results(os.path.join(folder, "verifier")), key
        lost = [k for k, ok in before.items() if ok and not last_res.get(k)]
        points.append({"min": round((at - start).total_seconds() / 60), "stubs": stubs,
                       "passed": {lib: sum(ok for k, ok in last_res.items() if k.startswith(lib + "::")) for lib in LIBS},
                       "gained": sum(1 for k, ok in last_res.items() if ok and not before.get(k)), "lost": len(lost),
                       "lost_in": by_file(k.split("::", 1)[1] for k in lost) if lost else {}})
        before = last_res
    end = results(os.path.join(trial, "verifier")) if trial else {}
    out = {"points": points, "lost_between_last_copy_and_end": sum(1 for k, ok in before.items() if ok and not end.get(k)),
           "ever_passed_but_not_at_end": None, "own_tests_on_reference": None}
    ever = set()
    for folder, _ in snaps:
        ever |= {k for k, ok in results(os.path.join(folder, "verifier")).items() if ok}
    out["ever_passed_but_not_at_end"] = len([k for k in ever if not end.get(k)]) if end else None
    mine = next((p for p in (os.path.join(trial or "", "artifacts", "app", "mytests"), os.path.join(snaps[-1][0], "mytests"))
                 if os.path.isdir(p)), None)
    if mine:
        out["own_tests_on_reference"] = own_tests_on_reference(home, mine)
    with open(saved, "w", encoding="utf-8") as f:
        json.dump(out, f)
    return out


def curve_lines(got):
    lines = ["   score over time (min: total = tinydb/sortedcontainers/cachetools, stubs left, +gained -lost):"]
    for p in got["points"]:
        per = [p["passed"][lib] for lib in LIBS]
        lines.append(f"     {p['min']:>4}: {sum(per):>3} = {'/'.join(map(str, per))}  stubs {p['stubs']}  +{p['gained']} -{p['lost']}"
                     + (f"  lost in {p['lost_in']}" if p["lost"] else ""))
    lines.append(f"   passed in some copy but not at the end: {got['ever_passed_but_not_at_end']}; lost after the last copy: "
                 f"{got['lost_between_last_copy_and_end']}")
    lines.append(f"   the agent's own tests against the reference libraries: {got['own_tests_on_reference']}")
    return lines


def cmd_curve(a):
    home = os.path.abspath(os.path.expanduser(a.home))
    missing = lacking()
    if missing:
        sys.exit("cannot grade: " + "; ".join(missing))
    for run in run_folders(home, a.runs):
        got = curve(home, run, a.again)
        print(f"== {os.path.basename(run)}")
        print("\n".join(curve_lines(got)) if got else "   no copies were taken during this run (it is from before the sensors)")
    return 0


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
        lines += [f"   {k}: {json.dumps(v) if isinstance(v, (dict, list)) else v}"
                  for k, v in session_sensors(read_jsonl(path)).items() if v not in (None, "", {}, [])]
    samples = sample_sensors(run_dir)
    if samples:
        lines.append("   container: " + json.dumps(samples))
    saved = os.path.join(run_dir, "sensors", "curve.json")
    if os.path.isfile(saved):
        lines += curve_lines(json.load(open(saved, encoding="utf-8")))
    elif glob.glob(os.path.join(run_dir, "sensors", "snap-*")):
        lines.append("   score over time: not graded yet; run `python3 bench.py curve` first")
    for lib, text in by_test_file(results(os.path.join(trial, "verifier"))).items():
        lines.append(f"   {lib} passed by test file: {text}")
    for lib in LIBS:
        tail = os.path.join(trial, "verifier", f"pytest_{lib}.txt")
        if os.path.isfile(tail):
            last = [x for x in open(tail, encoding="utf-8", errors="replace").read().splitlines() if x.strip()][-1:]
            lines.append(f"   {lib} grader's last line: {last[0][:160] if last else ''}")
    for lib, fails in failures(trial).items():
        kinds, private = failure_kinds(fails)
        lines.append(f"   {lib} failures {len(fails)}: {kinds}" + (f"; private names missing: {private}" if private else ""))
    lines.append("   to judge by: " + json.dumps(to_judge_by(run_dir, trial)))
    for state, record in saved_tasks(trial):
        if not isinstance(state.get("nodes"), dict):
            lines.append(f"   plan: {len(state.get('requirements') or [])} requirements, mode {state.get('mode')}")
        lines.append("   engine events: " + json.dumps(dict(collections.Counter(e.get("event") for e in record).most_common())))
        lines += ["     item " + row for row in item_rows(state, record)]
    return "\n".join(lines)


def to_judge_by(run_dir, trial):
    """The figures a verdict on a version rests on, in one line: what the plan was, whether its checks ever
    failed, what was left undone, what was lost, and how much of the time limit was not used."""
    def load(path):
        try:
            return json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    rec, res = load(os.path.join(run_dir, "bench.json")), load(os.path.join(trial, "result.json"))
    got = load(os.path.join(run_dir, "sensors", "curve.json"))
    out = {"skill_version": rec.get("skill_version"), "pi_version": rec.get("pi_version"), "counted": not not_counted(run_dir)}
    used = minutes(res.get("agent_execution"))
    if rec.get("hours") and isinstance(used, (int, float)):
        out["minutes_unused"] = round(rec["hours"] * 60 - used)
    if got.get("points"):
        out.update(stubs_left=got["points"][-1].get("stubs"), passed_then_lost=got.get("ever_passed_but_not_at_end"))
    for state, record in saved_tasks(trial):
        if isinstance(state.get("nodes"), dict):
            counts = engine_counts(state, record)
            out.update({k: counts.get(k) for k in ("first_plan", "nodes", "done", "failed_checks", "plan_changes",
                                                   "responses_that_reported")})
            out["reviews"] = sum(1 for e in record if e.get("event") in ("review", "synthesise"))  # 0.9 calls it synthesise
    return out


def cmd_analyze(a):
    home = os.path.abspath(os.path.expanduser(a.home))
    runs = run_folders(home, a.runs)
    if not runs:
        sys.exit(f"no run under {home}/runs yet")
    print("\n".join(analyse_run(r) for r in runs))
    left_out = [os.path.basename(r) for r in runs if not_counted(r)]
    if left_out:
        print("left out of the comparisons below (not counted): " + ", ".join(left_out))
    runs = [r for r in runs if not not_counted(r)]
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
    runs = run_folders(home, [a.run] if a.run else None)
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
    res = lambda n, name, text, ms=1000, err=False: {"type": "message", "timestamp": t0 % n, "message": {  # noqa: E731
        "role": "toolResult", "toolCallId": name, "toolName": "bash", "isError": err, "durationMs": ms,
        "content": [{"type": "text", "text": text}]}}
    ask = lambda n, cid, command, tokens: {"type": "message", "timestamp": t0 % n, "message": {  # noqa: E731
        "role": "assistant", "usage": {"input": tokens, "output": 50}, "durationMs": 5000, "stopReason": "toolUse",
        "content": [{"type": "toolCall", "id": cid, "name": "bash", "arguments": {"command": command}}]}}
    got = session_sensors([ask(0, "a", "cd /app && pytest -q mytests", 9000), res(2, "a", "3 failed, 12 passed in 1s", 120000),
                           ask(3, "b", "python3 s/decompose.py done 1 --task t", 31000),
                           res(4, "b", "ERROR [check_failed] x", 1000, True)])
    assert (got["own_tests_min:passed/failed"], got["engine_commands_min:name"], got["engine_errors"]) == \
        ("0:12/3", "3:done", {"check_failed": 1}), got
    assert (got["context_max"], got["tool_errors"], got["programs"], got["out_tokens_per_s"]) == \
        (31000, {"bash": 1}, {"pytest": 1, "python3": 1}, 10.0), got
    assert got["slowest_commands"][0] == "2.0 min at 0: cd /app && pytest -q mytests", got
    assert thin(list(range(10)), 4) == [0, 2, 5, 9]
    assert by_test_file({"tinydb::tests.test_tables::test_a": True, "tinydb::tests.test_tables::test_b": False}) == \
        {"tinydb": "test_tables 1/2"}
    new = {"plan": {"nodes": [{"id": "1", "title": "A", "check_cmd": "true"}, {"id": "2", "title": "B", "check": ["p"]}]},
           "nodes": {"1": {"state": "done", "tries": 1, "reported": {"Needs": True}}, "2": {"state": "given_up", "tries": 2}}}
    log = [{"ts": t0 % 0, "event": "started", "nodes": 2}, {"ts": t0 % 0, "event": "node_handed", "node": "1"},
           {"ts": t0 % 1, "event": "check_failed", "node": "1"},
           {"ts": t0 % 3, "event": "node_done", "node": "1", "reported": ["Needs"]}, {"ts": t0 % 4, "event": "plan_changed"}]
    got = engine_counts(new, log)
    assert (got["nodes"], got["done"], got["given_up"], got["failed_checks"], got["plan_changes"], got["responses_that_reported"]) \
        == (2, 1, 1, 1, 1, 1), got
    rows = item_rows(new, log)
    assert rows[0] == "1 done tries=1 min=3 check=command | A | REPORTED: ['Needs']" and "check=points" in rows[1], rows
    with tempfile.TemporaryDirectory() as tmp:  # which runs count
        trial = os.path.join(tmp, "job", "task__x")
        os.makedirs(trial)
        assert "no result" in not_counted(tmp)
        for exc, counts in ((None, True), ({"exception_type": "AgentTimeoutError"}, True),
                            ({"exception_type": "NonZeroAgentExitCodeError"}, False)):
            json.dump({"exception_info": exc}, open(os.path.join(trial, "result.json"), "w"))
            assert (not_counted(tmp) is None) == counts, exc
        json.dump({"stalled": "stopped at minute 3"}, open(os.path.join(tmp, "bench.json"), "w"))
        assert not_counted(tmp) == "stopped at minute 3" and run_folders(os.path.dirname(tmp), [tmp]) == [tmp]
    print("self-check: the summary and analysis counts hold")
    missing = lacking()
    print("\n".join(missing) if missing else "git, docker and uvx are here")
    return 1 if missing else 0


# ------------------------------------------------------------------ a stand-in model

class Mock(http.server.BaseHTTPRequestHandler):
    """An OpenAI-style chat endpoint that plays one fixed script: a first shell call that tries the executor
    script and lists the skill folder, then a closing line. It proves the harness, not a model."""

    SCRIPT = None  # another harness (research.py) gives its own first shell call

    def say(self, req):
        """The closing line; another harness may answer a request of its own here."""
        return "mock: finished"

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
        delta, why = {"role": "assistant", "content": self.say(req)}, "stop"
        if "BENCH-PING" in last_user:
            delta["content"] = "mock executor: pong"
        elif shell and not any(m.get("role") == "tool" for m in msgs):
            command = self.SCRIPT or (f"ls {SKILL_HOME}; if [ -f {SKILL_HOME}/bench-exec.sh ]; then sh {SKILL_HOME}/bench-exec.sh "
                       f"BENCH-PING; else python3 {SKILL_HOME}/scripts/decompose.py --help; fi; sleep 8; echo BENCH-SLEPT")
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
    r = sub.add_parser("run", help="one run of the task per arm named, one after the other")
    r.add_argument("arm", nargs="+", choices=ARMS, help="bare: no skill; skill: the agent does the items itself; "
                                                        "fresh: each item goes to a fresh agent (skill 0.7.5 only). "
                                                        "Several arms run in this order, and stop at one that fails")
    r.add_argument("--base-url", required=True, help="the model's OpenAI-style endpoint, as a container reaches it")
    r.add_argument("--model", required=True, help="the model name the endpoint expects")
    r.add_argument("--context", type=int, required=True, help="the context window the model is loaded with, in tokens")
    r.add_argument("--max-output", type=int, help="the most tokens of one reply, when the server sets a limit")
    r.add_argument("--pi", default="latest", help="the Pi version to run (default latest); give yours to match it")
    r.add_argument("--hours", type=float, default=5.0, help="time limit for the agent (default 5, as in the benchmark)")
    r.add_argument("--snap-minutes", type=float, default=10.0,
                   help="how often a copy of the work is kept for `curve` (default 10; about 11 MB each)")
    r.add_argument("--bash-timeout", type=int, default=900,
                   help="seconds a shell call of the agent may run when the model sets no limit (default 900)")
    r.add_argument("--stale-minutes", type=float, default=30.0,
                   help="stop a run whose agent has written nothing for this long (default 30; 0: never)")
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("summary", help="the summary of every run, or of one run folder")
    s.add_argument("run", nargs="?")
    s.set_defaults(fn=cmd_summary)
    c = sub.add_parser("curve", help="grade the copies taken during each run with the hidden tests; no model runs")
    c.add_argument("runs", nargs="*", help="run folders (default: every run)")
    c.add_argument("--again", action="store_true", help="grade again a run that already has its curve")
    c.set_defaults(fn=cmd_curve)
    z = sub.add_parser("analyze", help="what the logs of each run show beyond its score, to copy back")
    z.add_argument("runs", nargs="*", help="run folders (default: every run)")
    z.set_defaults(fn=cmd_analyze)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
