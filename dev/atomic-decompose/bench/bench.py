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

README.md beside this file says what each arm is and what to send back.
"""
import argparse
import datetime
import glob
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse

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
SHELL ["/bin/bash", "-c"]
RUN curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.2/install.sh | env -u NODE_VERSION bash \\
    && . "$HOME/.nvm/nvm.sh" && nvm install 22 && nvm alias default 22 \\
    && npm install -g --ignore-scripts @earendil-works/pi-coding-agent@{pi} && pi --version
"""
SKILL_HOME = "~/.agents/skills/atomic-decompose"  # where Harbor puts a skill for Pi
EXEC_SESSIONS = "/logs/agent/pi/exec-sessions"

ALONE = ("\n## How to work\n\nNobody is available to answer questions or approve a plan. Do not stop to ask: "
         "do the work directly and finish it.\n")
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
    tag = f"ad-bench-commit0-pi:{re.sub(r'[^A-Za-z0-9_.-]', '-', pi)}"
    if subprocess.run(["docker", "image", "inspect", tag], capture_output=True).returncode != 0:
        folder = os.path.join(home, "image")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "Dockerfile"), "w", encoding="utf-8", newline="\n") as f:
            f.write(DOCKERFILE.format(base=BASE_IMAGE, pi=pi))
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
    for state in sorted(glob.glob(os.path.join(trial, "artifacts", "**", "state.json"), recursive=True)):
        if ".atomic-decompose" not in state:
            continue
        rec = os.path.join(os.path.dirname(state), "record.jsonl")
        lines.append("   engine: " + json.dumps(engine_counts(
            json.load(open(state, encoding="utf-8")), read_jsonl(rec) if os.path.isfile(rec) else [])))
    return "\n".join(lines)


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
    print("self-check: the summary counts hold")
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
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
