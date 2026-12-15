#!/usr/bin/env python3
"""Inactivity watchdog for bench trials, with failure-state capture.

Harbor only enforces the wall-clock trial deadline: if the agent's tool call
blocks forever (e.g. a pytest run stuck on an infinite wait), the trial burns
the rest of its budget silently — this happened on the 2026-12-13 skill arm,
which hung at 42 min and lost 4 h 18 min to dead air.

This watchdog polls the agent container's pi session logs and, when the
session has gone stale for longer than --stale-min, CAPTURES diagnostic state
before acting (the filesystem is reaped afterwards, so capture must happen
first). Acting is escalated, least-destructive first:

  1. Graceful: kill the hung tool call only — the tool-shell process subtree
     under the pi agent (SIGTERM, then SIGKILL) — and wait to see if the
     session resumes. The agent usually records the tool error and carries on,
     so the trial keeps its remaining budget.
  2. Container kill: if the session is still stale after the grace window, or
     graceful killing failed or already happened MAX_GRACE times, kill the
     whole container so harbor ends the trial early.

The container kill path captures:

  ~/ad-bench/watchdog-failures/<UTC-ts>__<container>/
    meta.json          when/why it was killed, which capture steps succeeded
    docker-inspect.json
    session-tail.txt   last 64 KiB of the newest session log (raw JSONL)
    last-toolcall.json the last assistant tool calls (name + truncated args)
    processes.txt      process table at kill time (pid ppid state cwd cmd)
    recent-files.txt   files the agent touched recently, newest first
    plan-state.json    the skill's saved plan, if any

The watchdog stays lightweight: it copies state, it does not analyze it.
To investigate a capture afterwards:

    python3 bench-watchdog.py --report ~/ad-bench/watchdog-failures/<dir>

which prints a compact summary: kill reason, the last tool call that never
returned, processes that were running, recently edited files and plan state.

Container selection mirrors bench-dashboard.py: names containing "commit0",
excluding verifier and egress sidecars; env-main containers preferred.

Usage:
    python3 bench-watchdog.py [--stale-min 20] [--interval 60] [--once]
    python3 bench-watchdog.py --report <capture-dir>
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

CAPTURE_ROOT = os.path.expanduser("~/ad-bench/watchdog-failures")

# Runs inside the trial container: newest session log path, its mtime, the
# raw tail, and the last assistant tool calls parsed out of that tail.
# Stdlib only; the container shares the host clock.
SESSION_PROBE = r"""
import glob, json, os
fs = glob.glob('/logs/agent/pi/sessions/*.jsonl') + glob.glob('/logs/agent/pi/exec-sessions/*.jsonl')
if not fs:
    print(json.dumps({})); raise SystemExit
newest = max(fs, key=os.path.getmtime)
out = {"newest_session": newest, "mtime": os.path.getmtime(newest),
       "size": os.path.getsize(newest)}
with open(newest, 'rb') as fh:
    size = out["size"]
    if size > 65536:
        fh.seek(size - 65536)
    out["tail"] = fh.read().decode('utf-8', 'replace')
last_tool = None
for ln in reversed(out["tail"].splitlines()):
    try: e = json.loads(ln)
    except ValueError: continue
    m = e.get('message') or {}
    if m.get('role') != 'assistant': continue
    calls = [b for b in (m.get('content') or [])
             if isinstance(b, dict) and b.get('type') == 'toolCall']
    if calls:
        last_tool = [{"name": c.get('name'),
                      "args": str(c.get('arguments', c.get('args')))[:1500]}
                     for c in calls]
        break
out["last_tool_calls"] = last_tool
print(json.dumps(out))
"""

# Runs inside the trial container: graceful kill of a hung tool call. Finds
# the pi agent process(es) (`pi --print ...`), then kills only the tool-shell
# subtrees under them (SIGTERM, then SIGKILL) — never the agent, never anything
# outside those subtrees. Prints JSON {"agent_roots": [...], "killed": [...]}.
GRACEFUL_KILL_PROBE = r"""
import json, os, signal, time

def procs():
    out = {}
    for p in os.listdir('/proc'):
        if not p.isdigit():
            continue
        try:
            argv = [a.decode('utf-8', 'replace')
                    for a in open(f'/proc/{p}/cmdline', 'rb').read().split(b'\x00') if a]
            stat = open(f'/proc/{p}/stat').read().rsplit(') ', 1)[1].split()
            out[int(p)] = (int(stat[1]), argv)
        except OSError:
            continue
    return out

P = procs()
roots = [pid for pid, (ppid, argv) in P.items()
         if '--print' in argv and ('--mode' in argv or '--provider' in argv)]
if not roots:
    print(json.dumps({"agent_roots": [], "killed": []}))
    raise SystemExit

# Every descendant of a pi agent process is a tool process (pi spawns tool
# shells and nothing else), so all descendants are victims. Note: `bash -c
# <one command>` execs straight into the command, so the hung process is often
# a DIRECT child with no shell layer — filtering by shell name would miss it.
# BFS order puts parents before children; kill reversed (deepest first) so
# children die before their parents reparent them.
seen = set()
victims = []
for root in roots:
    queue = [pid for pid, (ppid, _) in P.items() if ppid == root]
    while queue:
        p = queue.pop(0)
        if p in seen:
            continue
        seen.add(p)
        victims.append(p)
        queue.extend(pid for pid, (ppid, _) in P.items() if ppid == p)
victims = [v for v in victims if v not in set(roots)]

for sig in (signal.SIGTERM, signal.SIGKILL):
    for pid in reversed(victims):
        try:
            os.kill(pid, sig)
        except OSError:
            pass
    if sig == signal.SIGTERM:
        time.sleep(2)

print(json.dumps({"agent_roots": roots,
                  "killed": [{"pid": p, "cmd": " ".join(P[p][1])[:160]}
                             for p in sorted(victims)]}))
"""

# After a graceful kill, give the agent this long to resume before escalating.
RESUME_GRACE_SEC = 180
# After this many graceful attempts on one container, stop trying: kill it.
MAX_GRACE = 2

# Runs inside the trial container: process table via /proc (the image has no
# `ps`), one line per process: pid ppid state cwd cmd.
PROCS_PROBE = r"""
import os
rows = []
for p in os.listdir('/proc'):
    if not p.isdigit():
        continue
    try:
        cmd = open(f'/proc/{p}/cmdline', 'rb').read().replace(b'\x00', b' ').decode('utf-8', 'replace').strip()
        stat = open(f'/proc/{p}/stat').read().rsplit(') ', 1)[1].split()
        try:
            cwd = os.readlink(f'/proc/{p}/cwd')
        except OSError:
            cwd = '?'
        rows.append((int(p), stat[1], stat[0], cwd, cmd[:200]))
    except OSError:
        continue
rows.sort()
for pid, ppid, state, cwd, cmd in rows:
    print(f"{pid:>7} {ppid:>7} {state} {cwd}  {cmd}")
"""

# Runs inside the trial container: what the agent touched recently and the
# saved skill plan, if any. Best-effort; GNU find assumed, degrades quietly.
FILES_PROBE = r"""
import glob, json
print("== recent files (last 6 h, newest first) ==")
try:
    import subprocess
    out = subprocess.run(
        ["find", "/app", "-type", "f", "-mmin", "-360",
         "-printf", "%T@ %s %p\n"],
        capture_output=True, text=True, timeout=20).stdout
    rows = []
    for ln in out.splitlines():
        parts = ln.split(" ", 2)
        if len(parts) == 3:
            rows.append((float(parts[0]), parts[1], parts[2]))
    rows.sort(reverse=True)
    for ts, size, path in rows[:60]:
        print(f"{ts:.0f} {size:>9} {path}")
except Exception as e:
    print(f"(find failed: {e})")
print("== plan state ==")
found = False
for f in glob.glob('/app/.atomic-decompose/*/state.json'):
    found = True
    print(f"--- {f}")
    print(open(f, errors='replace').read()[:4000])
if not found:
    print("(no plan state)")
"""


def sh(cmd, timeout=30):
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return out.stdout
    except subprocess.TimeoutExpired:
        return None
    except Exception:
        return None


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def agent_containers():
    """Running agent sandbox containers (verifier/sidecar excluded)."""
    out = sh(["docker", "ps", "--format", "{{.Names}}\t{{.ID}}"], timeout=15)
    result = []
    if not out:
        return result
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) == 2 and "commit0" in parts[0] \
                and "verifier" not in parts[0] and "sidecar" not in parts[0]:
            result.append({"name": parts[0], "id": parts[1]})
    # Prefer env-main if several match (dashboard rule).
    main = [c for c in result if "env-main" in c["name"]]
    return main or result


def container_json(cid, probe):
    out = sh(["docker", "exec", cid, "python3", "-c", probe], timeout=45)
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def capture_failure(c, stale_min, age_min, note=None):
    """Copy diagnostic state out of the container BEFORE killing it.

    Every step is best-effort: a failure is recorded in meta.json and the
    capture continues. Returns the capture directory path (or None).
    """
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    outdir = os.path.join(CAPTURE_ROOT, f"{ts}__{c['name']}")
    try:
        os.makedirs(outdir, exist_ok=True)
    except OSError as e:
        log(f"{c['name']}: cannot create capture dir: {e}")
        return None
    cid = c["id"]
    meta = {
        "container": c["name"], "container_id": cid,
        "killed_at_utc": ts, "stale_min_threshold": stale_min,
        "session_age_min_at_kill": round(age_min, 1),
        "steps": {},
    }
    if note:
        meta["note"] = note

    def step(name, fn):
        try:
            fn()
            meta["steps"][name] = "ok"
        except Exception as e:
            meta["steps"][name] = f"failed: {e}"

    def write_text(path, text):
        with open(os.path.join(outdir, path), "w") as fh:
            fh.write(text if text is not None else "(capture failed)\n")

    def do_inspect():
        write_text("docker-inspect.json", sh(["docker", "inspect", cid], timeout=20))

    session_info = {}

    def do_session():
        session_info.update(container_json(cid, SESSION_PROBE) or {})
        write_text("session-tail.txt", session_info.get("tail"))
        with open(os.path.join(outdir, "last-toolcall.json"), "w") as fh:
            json.dump(session_info.get("last_tool_calls"), fh, indent=2)

    def do_files():
        write_text("recent-files.txt",
                   sh(["docker", "exec", cid, "python3", "-c", FILES_PROBE], timeout=45))

    def do_ps():
        out = sh(["docker", "exec", cid, "python3", "-c", PROCS_PROBE], timeout=30)
        if not out or "Traceback" in out or out.startswith("OCI runtime"):
            out = sh(["docker", "top", cid], timeout=20)
        if not out or out.startswith("OCI runtime"):
            raise RuntimeError("proc probe and docker top both failed")
        write_text("processes.txt", out)

    step("docker_inspect", do_inspect)
    step("session_tail", do_session)
    step("recent_files_and_plan", do_files)
    step("processes", do_ps)

    # Plan state as parsed JSON too (the raw text is in recent-files.txt).
    plan = None
    try:
        plan_out = sh(["docker", "exec", cid, "python3", "-c",
                       "import glob;fs=glob.glob('/app/.atomic-decompose/*/state.json');"
                       "print(open(fs[0]).read() if fs else '')"], timeout=20)
        plan = json.loads(plan_out) if plan_out and plan_out.strip() else None
    except Exception:
        plan = None
    with open(os.path.join(outdir, "plan-state.json"), "w") as fh:
        json.dump(plan, fh, indent=2)
    meta["steps"]["plan_state"] = "ok" if plan is not None else "absent/failed"

    meta["newest_session"] = session_info.get("newest_session")
    meta["session_size_bytes"] = session_info.get("size")

    with open(os.path.join(outdir, "meta.json"), "w") as fh:
        json.dump(meta, fh, indent=2)
    return outdir


def graceful_kill(c):
    """Kill only the hung tool-call subtree inside the container.

    Returns the number of processes killed, or None if the probe failed or
    found nothing to kill (caller then escalates to a container kill).
    """
    out = sh(["docker", "exec", c["id"], "python3", "-c", GRACEFUL_KILL_PROBE],
             timeout=60)
    if not out or "Traceback" in out or out.startswith("OCI runtime"):
        return None
    try:
        killed = json.loads(out).get("killed", [])
    except ValueError:
        return None
    return len(killed) if killed else None


def check_once(stale_min, st):
    """One polling pass: escalate stale sessions, least-destructive first.

    st holds: "killed" (cids terminated), "grace" (cid -> graceful attempts),
    "waiting" (cid -> resume deadline after a graceful kill).
    """
    containers = agent_containers()
    if not containers:
        return
    running = {c["id"]: c for c in containers}

    # Containers we gracefully killed and are waiting on to resume.
    for cid in list(st["waiting"]):
        if cid not in running:
            log(f"{cid[:12]}: container gone after graceful kill — done")
            del st["waiting"][cid]
            continue
        info = container_json(cid, SESSION_PROBE)
        mtime = (info or {}).get("mtime")
        age = (time.time() - mtime) / 60.0 if mtime is not None else None
        if age is not None and age <= stale_min:
            log(f"{running[cid]['name']}: session resumed after graceful kill "
                "— trial continues")
            st["grace"].pop(cid, None)
            del st["waiting"][cid]
        elif time.time() > st["waiting"][cid]:
            c = running[cid]
            log(f"{c['name']}: still stale after graceful kill — "
                "escalating to container kill")
            capture_failure(c, stale_min, age if age is not None else -1,
                            note="still stale after graceful tool-call kill")
            sh(["docker", "kill", cid], timeout=60)
            st["killed"].add(cid)
            del st["waiting"][cid]

    for c in containers:
        cid = c["id"]
        if cid in st["killed"] or cid in st["waiting"]:
            continue
        info = container_json(cid, SESSION_PROBE)
        mtime = (info or {}).get("mtime")
        if mtime is None:
            # No session log yet (agent still starting) or probe failed —
            # neither is grounds for a kill.
            continue
        age_min = (time.time() - mtime) / 60.0
        if age_min <= stale_min:
            log(f"{c['name']}: alive, session {age_min:.0f} min old")
            continue
        log(f"{c['name']}: session stale {age_min:.0f} min "
            f"(>{stale_min:g}) — capturing state")
        capture_failure(c, stale_min, age_min)
        attempts = st["grace"].get(cid, 0)
        n = graceful_kill(c) if attempts < MAX_GRACE else None
        if n:
            st["grace"][cid] = attempts + 1
            st["waiting"][cid] = time.time() + RESUME_GRACE_SEC
            log(f"{c['name']}: killed {n} hung tool process(es) "
                f"(grace {attempts + 1}/{MAX_GRACE}); waiting up to "
                f"{RESUME_GRACE_SEC // 60} min for the session to resume")
        else:
            sh(["docker", "kill", cid], timeout=60)
            st["killed"].add(cid)
            log(f"{c['name']}: graceful kill not possible — container killed")


# ---------------------------------------------------------------- reporter

def report(dirpath):
    """Print a compact 'what happened' summary from a capture directory."""
    def load(name):
        p = os.path.join(dirpath, name)
        try:
            with open(p) as fh:
                return json.load(fh)
        except Exception:
            return None

    def text(name, limit=None):
        p = os.path.join(dirpath, name)
        try:
            with open(p, errors="replace") as fh:
                t = fh.read()
        except Exception:
            return None
        if limit:
            t = t[:limit]
        return t

    meta = load("meta.json") or {}
    print(f"== watchdog failure report: {meta.get('container', dirpath)} ==")
    print(f"Killed at {meta.get('killed_at_utc', '?')} UTC; session was stale "
          f"{meta.get('session_age_min_at_kill', '?')} min "
          f"(threshold {meta.get('stale_min_threshold', '?')} min)")
    if meta.get("note"):
        print(f"Note: {meta['note']}")
    steps = meta.get("steps", {})
    bad = {k: v for k, v in steps.items() if not str(v).startswith(("ok", "absent"))}
    print(f"Capture steps: {', '.join(f'{k}={v}' for k, v in steps.items())}")
    if bad:
        print(f"  !! incomplete capture: {bad}")

    print("\n-- last tool call (the one that never returned?) --")
    calls = load("last-toolcall.json")
    if calls:
        for c in calls:
            print(f"  {c.get('name')}: {c.get('args')}")
    else:
        print("  (none captured)")

    print("\n-- process table at kill time (pid ppid state cwd cmd) --")
    ps = text("processes.txt")
    if ps:
        for ln in ps.splitlines()[:30]:
            print(f"  {ln}")
    else:
        print("  (none captured)")

    print("\n-- files the agent touched last (newest first) --")
    rf = text("recent-files.txt")
    if rf:
        body = rf.split("== plan state ==", 1)[0]
        for ln in body.splitlines()[1:26]:
            if ln.strip():
                print(f"  {ln}")
    else:
        print("  (none captured)")

    plan = load("plan-state.json")
    if plan:
        items = [it for it in plan.get("items", [])
                 if it.get("status") != "dropped"]
        done = sum(1 for it in items if it.get("status") == "done")
        print(f"\n-- plan --\n  status={plan.get('status')}, "
              f"{done}/{len(items)} items done")
        for it in items:
            if it.get("status") != "done":
                print(f"  [{it.get('status')}] {it.get('title')}")

    tail = text("session-tail.txt", 1200)
    if tail:
        print(f"\n-- session tail (first 1200 bytes) --\n{tail}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--stale-min", type=float, default=20,
                    help="kill a trial whose session log is older than this "
                         "many minutes (default 20; worst observed turn is "
                         "~7 min of cold prefill, so 20 is safe)")
    ap.add_argument("--interval", type=float, default=60,
                    help="seconds between polls (default 60)")
    ap.add_argument("--once", action="store_true",
                    help="run a single pass and exit (for testing)")
    ap.add_argument("--report", metavar="CAPTURE_DIR",
                    help="print a summary of a captured failure and exit")
    args = ap.parse_args()

    if args.report:
        report(args.report)
        return

    st = {"killed": set(), "grace": {}, "waiting": {}}
    log(f"watchdog up: stale-min={args.stale_min:g} interval={args.interval:g} "
        f"capture-root={CAPTURE_ROOT}")
    while True:
        check_once(args.stale_min, st)
        if args.once:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()