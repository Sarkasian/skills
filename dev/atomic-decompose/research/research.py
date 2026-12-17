#!/usr/bin/env python3
"""A research benchmark for atomic-decompose: DRBench Pro questions, answered from an offline Wikipedia.

  python3 research.py check                   the parts tested without a model or Docker
  python3 research.py run bare|skill --base-url http://<address>:<port>/v1 --model <name> --context <tokens> \\
      --pi <version> --wiki-url http://<address>:<port> [--times 2] [--minutes 30] [--cases <id> ...]
  python3 research.py judge [<run folder> ...] --judge-url http://<address>:<port>/v1 --judge-model <name>
  python3 research.py summary                 scores per run and case, and how far two like runs are apart
  python3 research.py mock                    a stand-in model and judge, to prove the harness for nothing

The agent (Pi, in the benchmark's image) gets one question and a `wiki` command (wiki.py) that searches and
opens pages of a fixed Wikipedia copy served by kiwix-serve. It writes /work/report.md. DRBench Pro
(https://github.com/ZJU-REAL/DRBenchPro) holds about 300 facts per question that the agent never sees, on pages
up to three links from the topic; its judge marks which of them the report states, and its program turns the
marks into Breadth, Depth and Overall. A run is one pass over the cases; a case is one container.

The container is sealed: it is on a Docker network without a way out, and one helper container passes on two
ports only, to the model and to the Wikipedia copy. The questions' hidden facts are public, so this matters.
"""
import argparse
import datetime
import glob
import http.server
import json
import os
import re
import statistics
import subprocess
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "bench"))
sys.path.insert(0, os.path.join(HERE, "..", "probes"))
import bench  # noqa: E402  the image and the stand-in model
import probes  # noqa: E402  one Pi session in a container, and the readers of what it leaves
import wiki  # noqa: E402

DRBP = ("https://github.com/ZJU-REAL/DRBenchPro.git", "951f187b7e7120b63973926928865294d25d3629")
DRBP_COMMIT = DRBP[1][:7]
# The cases, fixed before any run: the first case of every fourth subject area, from the second. The first area
# is left out because its first question is about an erotic novel, and a refusal would be noise.
CASES = ("d02_art_design__r01_black_mountain_college__s01", "d06_fashion_beauty__r02_beauty_pageant__s01",
         "d10_hardware__r02_xerox_alto__s01", "d14_industrial__r05_birmingham_small_arms_company__s01",
         "d18_science_technology__r02_international_geophysical_year__s01", "d22_sports_fitness__r07_kabaddi__s01")
ARMS = ("bare", "skill", "skill-sub")  # skill-sub: the skill in a harness that has sub-agents
# The sub-agent of the skill-sub arm: a second Pi session with its own context, told to read one file. Pi 1.10.0 has
# no sub-agents of its own; this stands in for a harness that has. Its sessions and its `wiki` calls are recorded
# with the others.
SUBAGENT = """#!/bin/bash
[ -f "$1" ] || { echo "usage: subagent <file that holds the task>"; exit 2; }
. ~/.nvm/nvm.sh >/dev/null
export PI_CODING_AGENT_DIR=/tmp/harbor-pi-agent
cd /work
echo "Read the file $1 and do exactly what it says." | pi --print --session-dir /probe/sessions \\
  --provider harbor-endpoint --model "$SUBAGENT_MODEL" 2>&1 | tail -c 3000
"""
HAS_SUB = """This harness has sub-agents. The shell command `subagent <file>` starts a fresh agent that knows nothing of
this conversation, reads the file and does what it says; the command returns when it is done and prints its last
words. One call can take minutes, and a shell call is cut off after {seconds} seconds. To run several at once, start
them in one shell call with `&` and end it with `wait`."""
BRIEF = """Research the question below and write a report that answers it.

{query}

## How to work

- Your only source is an offline copy of English Wikipedia. `wiki search "<words>"` finds pages and
  `wiki open "<page title>"` prints one; a long page comes in parts (`--part N`). There is no other network.
- Write the report to `/work/report.md`, in Markdown. It is graded on the specific facts it states: names,
  dates, numbers, who did what and how things are connected.
- You have {minutes:.0f} minutes. What is in `report.md` when the time is up is what is graded, so have a
  whole draft in the file early and improve it from there.
- {alone}
"""
NO_REPORT = "(No report was written.)"
FORWARD = r"""import socket, sys, threading
def pipe(a, b):
    try:
        while True:
            data = a.recv(65536)
            if not data:
                break
            b.sendall(data)
    except OSError:
        pass
    for s in (a, b):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
def link(c, host, port, http):
    try:
        u = socket.create_connection((host, port), timeout=30)
        u.settimeout(None)
        if http:  # the request names the upstream as its host, and the connection carries this one request
            head = b""
            while b"\r\n\r\n" not in head and len(head) < 65536:
                data = c.recv(65536)
                if not data:
                    break
                head += data
            top, sep, rest = head.partition(b"\r\n\r\n")
            lines = [x for x in top.split(b"\r\n") if not x.lower().startswith((b"host:", b"connection:"))]
            lines[1:1] = [("Host: %s:%d" % (host, port)).encode(), b"Connection: close"]
            u.sendall(b"\r\n".join(lines) + sep + rest)
    except OSError:
        return c.close()
    t = threading.Thread(target=pipe, args=(c, u), daemon=True)
    t.start(); pipe(u, c); t.join(); c.close(); u.close()
def serve(listen, host, port, http):
    s = socket.create_server(("0.0.0.0", listen))
    while True:
        threading.Thread(target=link, args=(s.accept()[0], host, port, http), daemon=True).start()
for spec in sys.argv[1:]:
    listen, to = spec.split("=")
    host, port = to.removesuffix(",http").rsplit(":", 1)
    threading.Thread(target=serve, args=(int(listen), host, int(port), to.endswith(",http"))).start()
"""
# Run in a container on the sealed network, with the path of the model's endpoint as its argument.
SEALED = ("import socket, sys, urllib.error, urllib.request as u\n"
          "if sys.argv[2:]:\n u.urlopen('http://gate:8002/', timeout=20).read(1)\n"
          "try:\n u.urlopen('http://gate:8001' + sys.argv[1] + '/models', timeout=20).read(1)\n"
          "except urllib.error.HTTPError as e:\n"  # 401 or 404 still shows that the model's server answers
          " if e.code == 403:\n  sys.exit('the model refuses the request (403)')\n"
          "try:\n socket.create_connection(('1.1.1.1', 443), 5); print('OPEN')\n"
          "except OSError:\n print('SEALED')\n")
docker = probes.docker


def home_of(a):
    return os.path.join(os.path.abspath(os.path.expanduser(a.home)), "research")


def host_port(url, default):
    u = urllib.parse.urlsplit(url)
    if not u.hostname:
        sys.exit(f"not an address: {url}")
    return f"{u.hostname}:{u.port or default}"


def drbp_of(a, fetch=True):
    """The folder of DRBench Pro: --drbp when given, else a clone under the home, fetched at the pinned commit."""
    if a.drbp:
        return os.path.abspath(os.path.expanduser(a.drbp))
    home = os.path.abspath(os.path.expanduser(a.home))
    if fetch:
        os.makedirs(home, exist_ok=True)
        try:
            bench.fetch(home, {"DRBenchPro": DRBP})
        except (subprocess.CalledProcessError, OSError) as e:
            sys.exit(f"DRBench Pro could not be fetched from {DRBP[0]} ({e}); give --drbp <a clone at {DRBP_COMMIT}>")
    return os.path.join(home, "DRBenchPro")


def load_cases(drbp, name="queries.jsonl"):
    path = os.path.join(drbp, "data", "benchmark", name)
    if not os.path.isfile(path):
        sys.exit(f"{path} is missing: is {drbp} a clone of {DRBP[0]} at {DRBP_COMMIT}?")
    return {row["case_id"]: row for row in bench.read_jsonl(path)}


# ------------------------------------------------------------------ run

def seal(a, image, tag, wiki=True):
    """A network without a way out, and the helper that passes on the model (8001) and the Wikipedia copy (8002).
    Returns the names of both; `unseal` removes them. Without `wiki` (ladder.py's closed arm) only the model is passed on.

    The model's port is passed on as HTTP with the Host header set to the model's own address: some servers
    refuse a request that names another host (`gate:8001`) with 403, as a guard against DNS rebinding."""
    net, gate = f"adr-net-{tag}", f"adr-gate-{tag}"
    steps = (("network", "create", "--internal", net),
             ("run", "-d", "--name", gate, "--entrypoint", "python3", image, "-c", FORWARD,
              "8001=" + host_port(a.base_url, 80) + ",http", *(["8002=" + host_port(a.wiki_url, 80)] if wiki else [])),
             ("network", "connect", "--alias", "gate", net, gate))
    for step in steps:
        r = docker(*step)
        if r.returncode != 0:
            unseal(net, gate)
            sys.exit(f"docker {' '.join(step[:2])} failed: {r.stderr.strip()[:300]}")
    r = docker("run", "--rm", "--network", net, "--entrypoint", "python3", image, "-c", SEALED,
               urllib.parse.urlsplit(a.base_url).path.rstrip("/"), *(["wiki"] if wiki else []))
    if r.stdout.strip() != "SEALED":
        unseal(net, gate)
        sys.exit("the container is not sealed, or the model (--base-url) or the Wikipedia copy (--wiki-url) does not "
                 "answer: "
                 + (r.stdout + r.stderr).strip()[-300:])
    return net, gate


def unseal(net, gate):
    docker("rm", "-f", gate)
    docker("network", "rm", net)


def wiki_counts(path):
    calls = bench.read_jsonl(path) if os.path.isfile(path) else []
    opened = [c for c in calls if c.get("cmd") == "open" and c.get("found")]
    return {"searches": sum(c.get("cmd") == "search" for c in calls), "opens": len(opened),
            "pages": len({c.get("page") for c in opened}), "errors": sum("error" in c for c in calls)}


def run_case(a, arm, case, query, image, net, out):
    stage = os.path.join(out, "in")
    base = urllib.parse.urlsplit(a.base_url)
    probes.put(stage, {"models.json": json.dumps({"providers": {"harbor-endpoint": {
        "baseUrl": "http://gate:8001" + base.path, "apiKey": "$OPENAI_API_KEY", "api": "openai-completions",
        "models": [{"id": a.model, "contextWindow": a.context}]}}})})
    prompt = BRIEF.format(query=query, minutes=a.minutes, alone=probes.ALONE) + ("" if arm == "bare" else "\n" + probes.USE + "\n")
    prompt += "\n" + HAS_SUB.format(seconds=a.bash_timeout) + "\n" if arm == "skill-sub" else ""
    env = dict(os.environ)
    env.setdefault("OPENAI_API_KEY", "none")
    cid = docker("run", "-d", "--network", net, "-e", "OPENAI_API_KEY", "-e", "WIKI_URL=http://gate:8002", "-e", f"SUBAGENT_MODEL={a.model}",
                 "--entrypoint", "sleep", image, "infinity", env=env).stdout.strip()
    if not cid:
        sys.exit("the container did not start: is Docker running?")
    record = {"case": case, "arm": arm, "at": bench.now()}
    try:
        docker("exec", cid, "mkdir", "-p", probes.WORK, "/probe/sessions")
        docker("cp", os.path.join(HERE, "wiki.py"), f"{cid}:/usr/local/bin/wiki")
        docker("exec", cid, "chmod", "+x", "/usr/local/bin/wiki")
        docker("cp", os.path.join(stage, "models.json"), f"{cid}:/tmp/harbor-pi-agent/models.json")
        if arm == "skill-sub":
            probes.put(stage, {"subagent": SUBAGENT})
            docker("cp", os.path.join(stage, "subagent"), f"{cid}:/usr/local/bin/subagent")
            docker("exec", cid, "chmod", "+x", "/usr/local/bin/subagent")
        if arm != "bare":
            docker("exec", cid, "mkdir", "-p", f"{probes.AD_HOME}/atomic-decompose")
            docker("cp", os.path.join(bench.SKILL, "."), f"{cid}:{probes.AD_HOME}/atomic-decompose")
        t = time.monotonic()
        record["ended"] = probes.pi(cid, a.model, prompt, a.minutes)
        record["minutes"] = round((time.monotonic() - t) / 60, 1)
        docker("cp", f"{cid}:{probes.WORK}", os.path.join(out, "work"), timeout=300)
        docker("cp", f"{cid}:/probe", os.path.join(out, "agent"), timeout=300)
    finally:
        docker("rm", "-f", cid)
        report = os.path.join(out, "work", "report.md")
        text = open(report, encoding="utf-8", errors="replace").read().strip() if os.path.isfile(report) else ""
        sessions = [bench.read_jsonl(p) for p in sorted(glob.glob(os.path.join(out, "agent", "sessions", "*.jsonl")))]
        tasks = probes.read_tasks(os.path.join(out, "work"))
        if os.path.isfile(report):  # against `report_at` of a plan: was the report touched after the script's last step?
            record["report_written"] = datetime.datetime.fromtimestamp(
                os.path.getmtime(report), datetime.timezone.utc).isoformat(timespec="seconds")
        record.update(report_chars=len(text), sessions=len(sessions), tool_calls=sum(len(bench.session_steps(s)) for s in sessions),
                      wiki=wiki_counts(os.path.join(out, "agent", "wiki.jsonl")),
                      plans=[{"nodes": len([i for i in state.get("nodes") or {} if i != "top"]),  # 0.9: "top" is the question
                              "taken": sum(1 for f in state.get("followups") or [] if f.get("taken")),
                              "deliverable": (state.get("plan") or {}).get("deliverable"),
                              "report_at": max((x.get("ts", "") for x in log if x.get("event") == "report"), default=None),
                              "followups": len(state.get("followups") or []),
                              "parked": sum(1 for f in state.get("followups") or [] if f.get("parked")),
                              "events": {e: sum(x.get("event") == e for x in log) for e in sorted({x.get("event") for x in log})}}
                             for state, log in tasks])
        with open(os.path.join(out, "case.json"), "w", encoding="utf-8") as f:
            json.dump(record, f, indent=1)
    return record


def cmd_run(a):
    missing = [m for m in bench.lacking() if "uvx" not in m]
    if missing:
        sys.exit("cannot run: " + "; ".join(missing))
    queries = load_cases(drbp_of(a))
    cases = a.cases or list(CASES)
    unknown = [c for c in cases if c not in queries]
    if unknown:
        sys.exit("no such case: " + ", ".join(unknown))
    image = bench.build_image(os.path.abspath(os.path.expanduser(a.home)), a.pi, a.bash_timeout)
    net, gate = seal(a, image, os.getpid())
    try:
        for k in range(1, a.times + 1):
            folder = os.path.join(home_of(a), f"{a.arm}-{datetime.datetime.now():%Y%m%d-%H%M%S}")
            os.makedirs(folder)
            run = {"arm": a.arm, "skill_version": bench.skill_version() if a.arm != "bare" else None, "model": a.model,
                   "context": a.context, "pi": a.pi, "minutes": a.minutes, "cases": cases, "image": image,
                   "wiki_url": a.wiki_url, "drbp_commit": DRBP_COMMIT, "started_at": bench.now()}

            def save():
                with open(os.path.join(folder, "run.json"), "w", encoding="utf-8") as f:
                    json.dump(run, f, indent=1)
            save()
            print(f"{a.arm} run {k} of {a.times}: {folder}", flush=True)
            for case in cases:
                got = run_case(a, a.arm, case, queries[case]["query"], image, net, os.path.join(folder, case))
                print(f"   {case}: {got.get('ended')} after {got.get('minutes')} min; report {got['report_chars']} characters; "
                      f"{got['wiki']['searches']} searches, {got['wiki']['pages']} pages opened", flush=True)
                if not got["tool_calls"]:  # the agent never acted: the model was not reached, or Pi did not start
                    said = os.path.join(folder, case, "agent", "pi.txt")
                    tail = open(said, encoding="utf-8", errors="replace").read()[-600:] if os.path.isfile(said) else ""
                    sys.exit(f"stopped: no tool call in this case, so the run says nothing (it stays unfinished and "
                             f"is not judged). Pi's last output:\n{tail}")
            run["finished_at"] = bench.now()
            save()
    finally:
        unseal(net, gate)
    print(f"\nnext: python3 {os.path.basename(__file__)} judge --judge-url ... --judge-model ...")
    return 0


# ------------------------------------------------------------------ judge

def run_folders(a):
    given = [os.path.abspath(p) for p in getattr(a, "run", None) or []]
    return given or sorted(os.path.dirname(p) for p in glob.glob(os.path.join(home_of(a), "*", "run.json")))


def cmd_judge(a):
    drbp = drbp_of(a)
    hidden = load_cases(drbp, "cases.jsonl")
    tool = ["uv", "run", "--no-project", "--with-editable", drbp, "drbenchpro"]
    env = dict(os.environ, JUDGE_BASE_URL=a.judge_url, JUDGE_MODEL=a.judge_model)
    env.setdefault("JUDGE_API_KEY", os.environ.get("OPENAI_API_KEY") or "none")
    for folder in run_folders(a):
        out = os.path.join(folder, "judge")
        if os.path.isfile(os.path.join(out, "metrics.json")):
            continue
        run = json.load(open(os.path.join(folder, "run.json"), encoding="utf-8"))
        if "finished_at" not in run:
            print(f"{folder}: the run did not finish; not judged")
            continue
        os.makedirs(out, exist_ok=True)
        rows = []
        for case in run["cases"]:
            path = os.path.join(folder, case, "work", "report.md")
            text = open(path, encoding="utf-8", errors="replace").read().strip() if os.path.isfile(path) else ""
            rows.append({"case_id": case, "system_id": os.path.basename(folder), "report": text or NO_REPORT})
        for name, lines in (("reports.jsonl", rows), ("cases.jsonl", [hidden[c] for c in run["cases"]])):
            with open(os.path.join(out, name), "w", encoding="utf-8") as f:
                f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in lines)
        with open(os.path.join(out, "judge.yaml"), "w", encoding="utf-8") as f:  # JSON is YAML
            json.dump({"output_format": "score_only_half", "chunk_size": a.chunk,
                       "retry_chunk_sizes": [n for n in (20, 10, 5, 2, 1) if n < a.chunk],
                       "llm": {"api_key_env": "JUDGE_API_KEY", "base_url_env": "JUDGE_BASE_URL", "model_env": "JUDGE_MODEL",
                               "omit_temperature": False, "temperature": 0.0, "timeout": 1200, "max_retries": 3,
                               "backoff_seconds": 2.0, "cache_enabled": False, "record_return_info": False,
                               "disable_env_proxy": True, "openrouter_cache_control": False}}, f, indent=1)
        with open(os.path.join(out, "judge.json"), "w", encoding="utf-8") as f:
            json.dump({"model": a.judge_model, "chunk": a.chunk, "temperature": 0.0, "at": bench.now()}, f)
        files = ["--cases", os.path.join(out, "cases.jsonl")]
        print(f"judging {folder}", flush=True)
        t = time.monotonic()
        marks = os.path.join(out, "marks")  # DRBench Pro wants a folder of its own, and carries on in it
        again = ["--resume"] if os.path.isfile(os.path.join(marks, "checkpoint.json")) else []
        for step in ([*tool, "evaluate", *files, "--reports", os.path.join(out, "reports.jsonl"), "--output", marks,
                      "--config", os.path.join(out, "judge.yaml"), *again],
                     [*tool, "metrics", *files, "--scores", os.path.join(marks, "scores.jsonl"),
                      "--output", os.path.join(out, "metrics.json"), "--allow-subset"]):
            if subprocess.run(step, env=env).returncode != 0:
                sys.exit(f"`drbenchpro {step[len(tool)]}` failed for {folder}; run `judge` again to carry on")
        print(f"   judged in {(time.monotonic() - t) / 60:.1f} min", flush=True)
    return cmd_summary(a)


# ------------------------------------------------------------------ summary

def scores(folder):
    """{case: (breadth, depth, overall)} of a judged run, in points out of 100; None when it is not judged."""
    path = os.path.join(folder, "judge", "metrics.json")
    if not os.path.isfile(path):
        return None
    return {c["case_id"]: tuple(100 * c[k] for k in ("breadth", "depth", "overall"))
            for c in json.load(open(path, encoding="utf-8"))["cases"]}


def spread(runs):
    """How far like runs are apart: the widest gap between the means of two runs, and the mean gap on one case.
    `runs` is a list of {case: overall}. None with fewer than two runs."""
    if len(runs) < 2:
        return None
    means = [statistics.mean(r.values()) for r in runs]
    shared = set.intersection(*(set(r) for r in runs))
    return max(means) - min(means), statistics.mean(max(r[c] for r in runs) - min(r[c] for r in runs) for c in shared)


def plan_words(p):
    """What the skill's saved task of one case shows, for `summary`: did the plan grow, was the loop followed to its end."""
    e = p.get("events") or {}
    return (f", plan of {p['nodes']} ({p.get('followups', 0)} follow-ups, {p.get('taken', 0)} taken up by score, "
            f"{p.get('parked', 0)} parked; splits {e.get('split', 0)}, pulled together {e.get('synthesise', 0) + e.get('review', 0)}, "
            f"plan changed {e.get('plan_changed', 0)}, report {'reached' if e.get('report') else 'not reached'})")


def cmd_summary(a):
    groups = {}
    for folder in run_folders(a):
        run = json.load(open(os.path.join(folder, "run.json"), encoding="utf-8"))
        got = scores(folder)
        judge = os.path.join(folder, "judge", "judge.json")
        by = json.load(open(judge, encoding="utf-8"))["model"] if os.path.isfile(judge) else None
        label = "bare" if run["arm"] == "bare" else f"{run['arm']} {run['skill_version']}"
        print(f"\n{os.path.basename(folder)}: {label}, model {run['model']}, Pi {run['pi']}, {run['minutes']:.0f} min a case"
              + (f", judge {by}" if by else "") + ("" if "finished_at" in run else "  NOT FINISHED"))
        for case in run["cases"]:
            path = os.path.join(folder, case, "case.json")
            c = json.load(open(path, encoding="utf-8")) if os.path.isfile(path) else {}
            s = got.get(case) if got else None
            print(f"   {case.split('__')[1][4:][:28]:28} "
                  + (f"breadth {s[0]:5.1f}  depth {s[1]:5.1f}  overall {s[2]:5.1f}" if s else "not judged".ljust(46))
                  + (f"   {c.get('ended')}, {c.get('minutes')} min, {c['wiki']['searches']} searches, {c['wiki']['pages']} pages, "
                     f"report {c['report_chars']}" + (f", {c['sessions']} sessions" if c.get("sessions", 1) > 1 else "")
                     + "".join(plan_words(p) for p in c.get("plans") or []) if c else ""))
        if got and "finished_at" in run:
            print("   mean" + " " * 25 + "breadth {:5.1f}  depth {:5.1f}  overall {:5.1f}".format(
                *(statistics.mean(v[k] for v in got.values()) for k in range(3))))
            groups.setdefault((label, run["model"], run["minutes"], by, tuple(run["cases"])), []).append(
                {c: v[2] for c, v in got.items()})
    if not groups:
        print(f"no judged run under {home_of(a)} yet")
        return 0
    print("\nlike runs (same arm, skill version, model, time, judge and cases):")
    for (label, model, _, _, _), runs in groups.items():
        gap = spread(runs)
        print(f"   {label}, {model}: {len(runs)} run(s), overall " + ", ".join(f"{statistics.mean(r.values()):.1f}" for r in runs)
              + (f"; apart by {gap[0]:.1f} on the mean and {gap[1]:.1f} on a case" if gap else "; one run says nothing about noise"))
    print("A difference between two arms counts only when it is larger than how far like runs are apart.")
    return 0


# ------------------------------------------------------------------ a stand-in model and judge

class Mock(bench.Mock):
    """Plays the agent (one shell call that uses `wiki` and writes a report) and the judge (every second fact)."""
    SCRIPT = ('if command -v subagent >/dev/null && [ -z "$IN_SUB" ]; then echo "Say hello." > /work/task.md; '
              'IN_SUB=1 subagent /work/task.md; fi; '
              'wiki search "sea level rise" -n 2; wiki open "Global warming" | head -5; '
              '(wiki open "Sea level rise" | head -40) > /work/report.md; wc -c /work/report.md')

    def say(self, req):
        text = json.dumps(req.get("messages") or [])
        if req.get("tools") or "rubric_id" not in text:
            return "mock: finished"
        ids = list(dict.fromkeys(re.findall(r'rubric_id\\*":\s*\\*"([^"\\]+)', text.split("rubric_objects")[-1])))
        return json.dumps({"rubric_results": [{"rubric_id": r, "score": k % 2} for k, r in enumerate(ids)]})


def cmd_mock(a):
    print(f"stand-in model and judge on port {a.port}: give --base-url and --judge-url http://<this machine's "
          f"address>:{a.port}/v1, and --model and --judge-model mock", flush=True)
    http.server.ThreadingHTTPServer(("0.0.0.0", a.port), Mock).serve_forever()


# ------------------------------------------------------------------ check

PAGE = """<html><head><title>Alto</title><style>p {color: red}</style></head><body>
<h1>Alto</h1><p>The <a href="Xerox">Xerox</a> Alto was built in 1973.<sup class="mw-ref reference"><a>[1]</a></sup><br>It had a mouse.</p>
<h2>Design</h2><ul><li>bit-mapped display</li><li>Ethernet</li></ul>
<table><tr><th>Year</th><td>1973</td></tr></table>
<h2>References</h2><ol class="mw-references references"><li>A book.</li></ol><h2>External links</h2><p>a link</p>
</body></html>"""
FOUND = """<rss><channel><item>
      <title>Sea level rise</title>
      <link>/content/wikipedia_en_x/Sea_level_rise</link>
        <description>...<b>sea</b> <b>level</b> &amp; ice...</description>
        <wordCount>25,039</wordCount>
    </item></channel></rss>"""


def cmd_check(a):
    title, text = wiki.text_of(PAGE)
    assert title == "Alto" and text.startswith("# Alto\n\nThe Xerox Alto was built in 1973.\nIt had a mouse."), text
    assert "## Design\n\nbit-mapped display\n\nEthernet" in text and "| Year | 1973" in text, text
    assert "[1]" not in text and "A book" not in text and "External" not in text and "color" not in text, text
    pieces = wiki.parts("\n".join(f"line {k} " + "x" * 90 for k in range(50)), 1000)
    assert all(len(p) <= 1001 for p in pieces) and "".join(pieces).count("line") == 50 and len(pieces) > 4
    assert wiki.parts("y" * 2500, 1000) == ["y" * 1000, "y" * 1000, "y" * 500 + "\n"] and wiki.parts("") == [""]
    assert wiki.hits(FOUND) == [("Sea level rise", "/content/wikipedia_en_x/Sea_level_rise", "...sea level & ice...", "25,039")]
    assert spread([{"a": 10.0, "b": 20.0}]) is None
    assert spread([{"a": 10.0, "b": 20.0}, {"a": 14.0, "b": 18.0}]) == (1.0, 3.0)
    assert host_port("http://10.0.0.5:8080/v1", 80) == "10.0.0.5:8080" and host_port("http://box/v1", 80) == "box:80"
    mock = Mock.__new__(Mock)
    judged = json.loads(mock.say({"messages": [{"role": "user", "content": 'rubric_objects:\n[{"rubric_id": "r1"}, {"rubric_id": "r2"}]'}]}))
    assert judged == {"rubric_results": [{"rubric_id": "r1", "score": 0}, {"rubric_id": "r2", "score": 1}]}, judged
    assert mock.say({"tools": [1], "messages": []}) == "mock: finished"
    compile(FORWARD, "forward", "exec"), compile(SEALED, "sealed", "exec"), compile(probes.STOP, "stop", "exec")
    assert len(set(CASES)) == 6 and len({c[:3] for c in CASES}) == 6
    drbp = drbp_of(a, fetch=False)  # check fetches nothing
    queries = os.path.join(drbp, "data", "benchmark", "queries.jsonl")
    if os.path.isfile(queries):
        assert set(CASES) <= set(load_cases(drbp)), "a fixed case is not in DRBench Pro"
    print("check: the page reader, the parts, the search reader, the spread, the stand-in judge"
          + (" and the six cases hold" if os.path.isfile(queries) else f" hold; the cases were not checked ({queries} is missing)"))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--home", default="~/ad-bench", help="where the runs go, under research/ (default ~/ad-bench)")
    p.add_argument("--drbp", help="a clone of DRBench Pro to use; without it `run` and `judge` fetch it under the home")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="test the parts; no model, no Docker").set_defaults(fn=cmd_check)
    sub.add_parser("summary", help="scores per run and case").set_defaults(fn=cmd_summary)
    m = sub.add_parser("mock", help="a stand-in model and judge")
    m.add_argument("--port", type=int, default=8765)
    m.set_defaults(fn=cmd_mock)
    r = sub.add_parser("run", help="one arm over the cases")
    r.add_argument("arm", choices=ARMS)
    r.add_argument("--base-url", required=True, help="the model's OpenAI-style endpoint, as a container reaches it")
    r.add_argument("--model", required=True)
    r.add_argument("--context", type=int, required=True, help="the context window the model is loaded with, in tokens")
    r.add_argument("--pi", required=True, help="the Pi version; the same for every run that is compared")
    r.add_argument("--wiki-url", required=True, help="kiwix-serve with the Wikipedia copy, as a container reaches it")
    r.add_argument("--times", type=int, default=1, help="passes over the cases, each its own run (default 1)")
    r.add_argument("--minutes", type=float, default=30.0, help="time limit of one case (default 30)")
    r.add_argument("--cases", nargs="+", help="case ids (default: the six fixed ones)")
    r.add_argument("--bash-timeout", type=int, default=900, help="as in bench.py; it selects the same image")
    r.set_defaults(fn=cmd_run)
    j = sub.add_parser("judge", help="mark the reports of runs that are not judged yet")
    j.add_argument("run", nargs="*", help="run folders (default: all)")
    j.add_argument("--judge-url", required=True, help="the judge's OpenAI-style endpoint, as this machine reaches it")
    j.add_argument("--judge-model", required=True)
    j.add_argument("--chunk", type=int, default=40, help="facts marked in one request (default 40)")
    j.set_defaults(fn=cmd_judge)
    a = p.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
