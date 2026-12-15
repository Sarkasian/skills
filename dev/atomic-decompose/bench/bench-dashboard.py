#!/usr/bin/env python3
"""Live dashboard for atomic-decompose bench runs.

Serves a web page that shows every run under ~/ad-bench/runs: what is
running right now (elapsed vs budget, turns, tool calls, tokens,
compactions, skill-plan progress, stubs implemented) and what already
finished (final score, per library). Read-only by design: it only reads
files and asks docker for status, never touches a run or a container.

    python3 bench-dashboard.py              # http://localhost:8766
    python3 bench-dashboard.py --port 9000

Live numbers for a running trial are read from inside its container (the
Pi session log and, for the skill arm, the skill's saved plan); finished
numbers come from the collected artifacts. Everything degrades to "-"
when docker, a container, or a file is missing.
"""
import argparse
import glob
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PAGE = """<!doctype html>
<meta charset="utf-8">
<title>ad-bench dashboard</title>
<style>
 body{background:#111418;color:#d8dee6;font:14px/1.45 system-ui,sans-serif;margin:0;padding:24px}
 h1{font-size:19px;margin:0 0 4px} .sub{color:#7d8894;font-size:12.5px;margin-bottom:18px}
 .dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px;vertical-align:1px}
 .up{background:#3fb950}.down{background:#f85149}.unk{background:#8b949e}
 .card{background:#1a1f26;border:1px solid #2b323c;border-radius:10px;padding:16px 18px;margin:0 0 14px;max-width:880px}
 .card h2{font-size:15.5px;margin:0 0 2px} .arm{color:#58a6ff} .phase{font-size:12px;color:#9aa7b4}
 .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px 18px;margin:12px 0 4px}
 .k{color:#7d8894;font-size:11.5px;text-transform:uppercase;letter-spacing:.4px}
 .v{font-size:17px;font-variant-numeric:tabular-nums}
 .bar{height:7px;background:#2b323c;border-radius:4px;overflow:hidden;margin-top:5px}
 .bar>div{height:100%;background:#58a6ff;border-radius:4px}
 .bar>div.done{background:#3fb950} .bar>div.bad{background:#f85149}
 table{border-collapse:collapse;width:100%;max-width:1080px}
 th,td{text-align:left;padding:7px 12px 7px 0;border-bottom:1px solid #232936;font-size:13px;white-space:nowrap}
 th{color:#7d8894;font-size:11.5px;text-transform:uppercase;letter-spacing:.4px}
 .chip{display:inline-block;background:#232936;border-radius:5px;padding:1px 7px;margin-right:5px;font-size:12px}
 .score{font-variant-numeric:tabular-nums;font-weight:600}
 .fail{color:#f85149} .warn{color:#d29922} .ok{color:#3fb950}
 .muted{color:#7d8894} .plan{margin-top:10px;font-size:13px}
 .plan .item{color:#9aa7b4} .plan .item b{color:#d8dee6}
</style>
<h1>ad-bench <span class="muted">live</span></h1>
<div class="sub" id="sub">loading…</div>
<div id="live"></div>
<div id="hist"></div>
<script>
const fmt = n => n==null ? "—" : (n>=1e6 ? (n/1e6).toFixed(2)+"M" : n>=1000 ? (n/1000).toFixed(1)+"k" : ""+n);
const mins = m => m==null ? "—" : (m>=60 ? (m/60).toFixed(1)+"h" : m.toFixed(0)+"m");
const ago = s => s==null ? "—" : s<90 ? s.toFixed(0)+"s ago" : (s/60).toFixed(0)+"m ago";
function bar(frac, cls){ frac=Math.max(0,Math.min(1,frac||0));
  return `<div class="bar"><div class="${cls||''}" style="width:${(frac*100).toFixed(1)}%"></div></div>`; }
function liveCard(r){
  const el = r.elapsed_min!=null && r.budget_min ? r.elapsed_min/r.budget_min : null;
  let plan = "";
  if (r.plan){ const p=r.plan, f=p.total?p.done/p.total:0;
    plan = `<div class="plan"><div class="k">skill plan</div>
      <div class="v">${p.done}/${p.total} items done ${p.running?`<span class="warn">(${p.running} running)</span>`:""}</div>
      ${bar(f, f>=1?"done":"")}
      ${p.current?`<div class="item">now: <b>${p.current}</b></div>`:""}</div>`; }
  let stubs = "";
  if (r.stubs){ const f=r.stubs.total?r.stubs.done/r.stubs.total:0;
    stubs = `<div><div class="k">stubs implemented</div><div class="v">${r.stubs.done}/${r.stubs.total}</div>${bar(f)}</div>`; }
  return `<div class="card"><h2><span class="arm">${r.arm}</span> · ${r.name}
      <span class="phase">— ${r.phase}${r.container?" · container up":""}${r.log_age_s!=null?` · log ${ago(r.log_age_s)}`:""}</span></h2>
    <div class="muted">${r.model||""} · ctx ${r.context??"?"} · budget ${mins(r.budget_min)}</div>
    <div class="grid">
      <div><div class="k">elapsed / budget</div><div class="v">${mins(r.elapsed_min)} / ${mins(r.budget_min)}</div>${bar(el)}</div>
      <div><div class="k">turns</div><div class="v">${r.turns??"—"}</div></div>
      <div><div class="k">tool calls</div><div class="v">${r.tool_calls??"—"}</div></div>
      <div><div class="k">compactions</div><div class="v">${r.compactions??"—"}</div></div>
      <div><div class="k">tokens in</div><div class="v">${fmt(r.tokens_in)}</div><div class="muted">${r.cache_read?fmt(r.cache_read)+" cached":"—"}</div></div>
      <div><div class="k">tokens out</div><div class="v">${fmt(r.tokens_out)}</div></div>
      ${stubs}
    </div>${plan}</div>`; }
function histRow(r){
  const s = r.score; let scoreCell = `<span class="muted">not graded</span>`;
  if (s){ const pct=s.expected_total?100*s.total_passed/s.expected_total:0;
    const cls = pct>=70?"ok":pct>=40?"warn":"fail";
    const chips = Object.entries(s.per_library||{}).map(([lib,v]) =>
      `<span class="chip">${lib} ${v.passed}/${v.expected_total}</span>`).join("");
    scoreCell = `<span class="score ${cls}">${s.total_passed}/${s.expected_total}</span>
      <span class="muted">(${pct.toFixed(0)}%)</span><br>${chips}`; }
  const exc = r.exception ? `<span class="fail">${r.exception}</span>` : (r.phase==="failed"?`<span class="fail">failed</span>`:"");
  return `<tr><td><span class="arm">${r.arm}</span><br><span class="muted">${r.name}</span></td>
    <td>${mins(r.elapsed_min)}${r.agent_minutes!=null?`<br><span class="muted">agent ${r.agent_minutes}m</span>`:""}</td>
    <td>${scoreCell}</td>
    <td>${r.turns??"—"} / ${r.tool_calls??"—"}</td>
    <td>${fmt(r.tokens_in)} in<br><span class="muted">${fmt(r.tokens_out)} out · ${r.compactions??"?"} comp</span></td>
    <td>${exc||"—"}</td></tr>`; }
async function tick(){
  try{
    const d = await (await fetch("/json")).json();
    const eng = d.engine;
    document.getElementById("sub").innerHTML =
      `<span class="dot ${eng.status}"></span>engine ${eng.status==="up"?("up · "+(eng.models||[]).join(", ")):(eng.status==="down"?"DOWN":"unknown")}` +
      ` · updated ${ago((Date.now()-d.updated*1000)/1000)} · auto-refresh 10s`;
    const live = d.runs.filter(r=>r.phase==="running"||r.phase==="starting"||r.phase==="grading"||r.phase==="queued");
    const hist = d.runs.filter(r=>!live.includes(r)).reverse();
    document.getElementById("live").innerHTML =
      live.length ? "<h1 style='font-size:15px'>Running now</h1>"+live.map(liveCard).join("") : "<div class='muted'>Nothing running.</div>";
    document.getElementById("hist").innerHTML = hist.length ?
      "<h1 style='font-size:15px;margin-top:22px'>Finished</h1><table><tr><th>run</th><th>time</th><th>score (per library)</th><th>turns / calls</th><th>tokens</th><th>ended</th></tr>"+hist.map(histRow).join("")+"</table>" : "";
  }catch(e){ document.getElementById("sub").textContent = "dashboard error: "+e; }
}
tick(); setInterval(tick, 10000);
</script>
"""


def sh(args, timeout=25):
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return out.stdout if out.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def session_counts_from_paths(paths):
    """turns / tool calls / compactions / tokens from Pi session jsonl files."""
    tot = {"turns": 0, "tool_calls": 0, "compactions": 0,
           "tokens_in": 0, "tokens_out": 0, "cache_read": 0}
    for path in paths:
        try:
            fh = open(path, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                ty = e.get("type")
                if ty == "compaction":
                    tot["compactions"] += 1
                elif ty == "message":
                    m = e.get("message") or {}
                    if m.get("role") != "assistant":
                        continue
                    tot["turns"] += 1
                    u = m.get("usage") or {}
                    tot["tokens_in"] += u.get("input") or 0
                    tot["tokens_out"] += u.get("output") or 0
                    tot["cache_read"] += u.get("cacheRead") or 0
                    tot["tool_calls"] += sum(
                        1 for b in (m.get("content") or [])
                        if isinstance(b, dict) and b.get("type") == "toolCall")
    return tot


# Runs inside the trial container: parses the session logs exactly like the
# host-side code above, plus the skill's saved plan and progress.py.
CONTAINER_PROBE = r"""
import glob, json
tot = {"turns":0,"tool_calls":0,"compactions":0,"tokens_in":0,"tokens_out":0,"cache_read":0}
for f in glob.glob('/logs/agent/pi/sessions/*.jsonl') + glob.glob('/logs/agent/pi/exec-sessions/*.jsonl'):
    try:
        fh = open(f, errors='replace')
    except OSError:
        continue
    for line in fh:
        try: e = json.loads(line)
        except ValueError: continue
        ty = e.get('type')
        if ty == 'compaction': tot['compactions'] += 1
        elif ty == 'message':
            m = e.get('message') or {}
            if m.get('role') != 'assistant': continue
            tot['turns'] += 1
            u = m.get('usage') or {}
            tot['tokens_in'] += u.get('input') or 0
            tot['tokens_out'] += u.get('output') or 0
            tot['cache_read'] += u.get('cacheRead') or 0
            tot['tool_calls'] += sum(1 for b in (m.get('content') or []) if isinstance(b, dict) and b.get('type') == 'toolCall')
    fh.close()
plan = None
for f in glob.glob('/app/.atomic-decompose/*/state.json'):
    try: st = json.load(open(f))
    except Exception: continue
    items = [it for it in st.get('items', []) if it.get('status') != 'dropped']
    running = [it for it in items if it.get('status') in ('running', 'in_progress', 'active')]
    plan = {"total": len(items),
            "done": sum(1 for it in items if it.get('status') == 'done'),
            "running": len(running),
            "current": (running[0].get('title') if running else None),
            "status": st.get('status')}
    break
print(json.dumps({"sessions": tot, "plan": plan}))
"""


def docker_live(cid):
    """Session stats + skill plan from inside the container. None on failure."""
    out = sh(["docker", "exec", cid, "python3", "-c", CONTAINER_PROBE], timeout=30)
    if not out:
        return None
    try:
        return json.loads(out)
    except ValueError:
        return None


def docker_stubs(cid, cache):
    """Stubs implemented per progress.py, cached for a minute (it imports libs)."""
    now = time.time()
    if cid in cache and now - cache[cid][0] < 60:
        return cache[cid][1]
    out = sh(["docker", "exec", cid, "python3", "/app/progress.py"], timeout=40)
    val = None
    if out:
        m = re.search(r"(\d+)\s*/\s*(\d+)\s*(?:implemented|stubs)?", out)
        if m:
            val = {"done": int(m.group(1)), "total": int(m.group(2))}
    cache[cid] = (now, val)
    return val


def containers_by_name():
    """Running task containers (the agent sandbox), verifier containers excluded."""
    out = sh(["docker", "ps", "--format", "{{.Names}}\t{{.ID}}"], timeout=15)
    result = []
    for line in (out or "").splitlines():
        parts = line.split("\t")
        if len(parts) == 2 and "commit0" in parts[0] and "verifier" not in parts[0] and "sidecar" not in parts[0]:
            started = sh(["docker", "inspect", "--format", "{{.State.StartedAt}}", parts[1]], timeout=10)
            result.append({"name": parts[0], "id": parts[1], "started_at": (started or "").strip()})
    return result


def started_epoch(iso):
    # docker prints e.g. 2026-12-12 12:34:56.789012345 +0000 UTC m=+1.234
    m = re.match(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", iso or "")
    if not m:
        return None
    try:
        import datetime
        return datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").timestamp()
    except ValueError:
        return None


def trial_of(run_dir):
    trials = sorted(glob.glob(os.path.join(run_dir, "*", "*__*")))
    return trials[-1] if trials else None


def engine_status(url):
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            data = json.load(r)
        return {"status": "up", "models": [m.get("id") for m in data.get("data", [])]}
    except Exception:
        return {"status": "down"}


class Dashboard:
    def __init__(self, home, engine_url):
        self.home = home
        self.engine_url = engine_url
        self.lock = threading.Lock()
        self.snapshot = {"updated": 0, "engine": {"status": "unk"}, "runs": []}
        self._stubs_cache = {}
        self._stop = False

    def collect(self):
        snap = {"updated": time.time(), "engine": engine_status(self.engine_url), "runs": []}
        containers = containers_by_name()
        used = set()
        run_dirs = sorted(glob.glob(os.path.join(self.home, "runs", "*")))
        for run_dir in run_dirs:
            rec = {"name": os.path.basename(run_dir)}
            bench = read_json(os.path.join(run_dir, "bench.json")) or {}
            rec["arm"] = bench.get("arm") or rec["name"].split("-")[0]
            rec["model"] = bench.get("model")
            rec["context"] = bench.get("context")
            budget = bench.get("hours")
            rec["budget_min"] = budget * 60 if budget else None
            trial = trial_of(run_dir)
            rec["trial"] = os.path.basename(trial) if trial else None

            # --- finished state (host artifacts) ---
            res = read_json(os.path.join(trial, "result.json")) if trial else None
            if res:
                span = res.get("agent_execution") or {}
                rec["agent_minutes"] = _minutes(span)
                rec["elapsed_min"] = rec["agent_minutes"]
                use = res.get("agent_result") or {}
                if use.get("n_input_tokens") is not None:
                    rec["tokens_in"] = use.get("n_input_tokens")
                    rec["cache_read"] = use.get("n_cache_tokens")
                    rec["tokens_out"] = use.get("n_output_tokens")
                score = read_json(os.path.join(trial, "verifier", "score_breakdown.json"))
                if score:
                    rec["score"] = {"total_passed": score.get("total_passed"),
                                    "expected_total": score.get("expected_total"),
                                    "per_library": {lib: {"passed": v.get("passed"),
                                                          "expected_total": v.get("expected_total")}
                                                    for lib, v in (score.get("per_library") or {}).items()}}
                exc = res.get("exception_info")
                if exc:
                    rec["exception"] = (exc.get("exception_type") or exc.get("type") or "error")
                rec["phase"] = "finished" if score else "failed"
                files = (glob.glob(os.path.join(trial, "agent", "pi", "sessions", "*.jsonl"))
                         + glob.glob(os.path.join(trial, "agent", "pi", "exec-sessions", "*.jsonl")))
                if files:
                    for k, v in session_counts_from_paths(files).items():
                        rec.setdefault(k, v)
                snap["runs"].append(rec)
                continue

            # --- live state (container) ---
            match = None
            if trial:
                needle = os.path.basename(trial).lower()
                cands = [c for c in containers if c["name"].lower().startswith(needle[:40]) and c["id"] not in used]
                main = [c for c in cands if "env-main" in c["name"]]
                match = (main or cands or [None])[0]
            if match is None and containers:
                # serial bench: one container at a time; pair it with the newest ungraded run
                free = [c for c in containers if c["id"] not in used]
                if len([r for r in snap["runs"] if r.get("phase") == "running"]) == 0:
                    match = free[0] if free else None
            log = os.path.join(trial, "trial.log") if trial else None
            if log and os.path.exists(log):
                rec["log_age_s"] = time.time() - os.path.getmtime(log)
            if match:
                used.add(match["id"])
                rec["container"] = match["name"]
                rec["phase"] = "running"
                st = started_epoch(match["started_at"])
                if st:
                    rec["elapsed_min"] = (time.time() - st) / 60
                live = docker_live(match["id"])
                if live:
                    for k, v in (live.get("sessions") or {}).items():
                        rec[k] = v
                    if live.get("plan"):
                        rec["plan"] = live["plan"]
                rec["stubs"] = docker_stubs(match["id"], self._stubs_cache)
            elif trial:
                rec["phase"] = "grading" if os.path.exists(os.path.join(trial, "verifier")) else "starting"
            else:
                rec["phase"] = "queued"
            snap["runs"].append(rec)
        with self.lock:
            self.snapshot = snap

    def loop(self):
        cycle = float(os.environ.get("AD_DASH_REFRESH", "15"))
        while not self._stop:
            t0 = time.time()
            try:
                self.collect()
            except Exception:
                pass
            time.sleep(max(1.0, cycle - (time.time() - t0)))

    def get(self):
        with self.lock:
            return json.dumps(self.snapshot)


def _minutes(span):
    try:
        from datetime import datetime
        t = [datetime.fromisoformat(span[k].replace("Z", "+00:00"))
             for k in ("started_at", "finished_at")]
        return round((t[1] - t[0]).total_seconds() / 60, 1)
    except (KeyError, ValueError, AttributeError):
        return None


class Handler(BaseHTTPRequestHandler):
    dash = None

    def do_GET(self):
        if self.path.split("?")[0] in ("/", "/index.html"):
            body, ctype = PAGE.encode(), "text/html; charset=utf-8"
        elif self.path.split("?")[0] == "/json":
            body, ctype = self.dash.get().encode(), "application/json"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8766)
    ap.add_argument("--home", default=os.path.expanduser("~/ad-bench"),
                    help="bench home (default ~/ad-bench)")
    ap.add_argument("--engine-url", default="http://127.0.0.1:8080/v1/models",
                    help="OpenAI-compatible /v1/models URL to probe")
    a = ap.parse_args()
    dash = Dashboard(os.path.abspath(os.path.expanduser(a.home)), a.engine_url)
    Handler.dash = dash
    threading.Thread(target=dash.loop, daemon=True).start()
    print(f"dashboard on http://localhost:{a.port}  (home: {dash.home})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()