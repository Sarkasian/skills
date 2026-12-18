# Runbook: running the tests of atomic-decompose 0.10.0

The owner's steps for each pair, from before the first run to `results` (TDD §9). Every command is run from the root of the skills checkout, on the build branch. `TRIAL` below stands for `python3 dev/atomic-decompose/trial/trial.py`; each code block writes it out. The hand checks are in `HAND-CHECKS.md`; this file points to them and does not repeat them.

Words in angle brackets are yours to fill in: `<out>` is the trials folder, outside the repository; `<task>` a task id (its folder's name under `dev/atomic-decompose/tasks/judged/` or `tuning/`); `<model>`, `<base url>`, `<wiki url>` and `<image>` are the Pi pair's model id, model host, Wikipedia copy and container image; `<k>` an attempt number. `--n <n>` is 1 or 2, which of the two like runs. Every command takes `--dry-run`: it prints what it would do and writes nothing.

A refusal prints `ERROR [<code>] <what is wrong and what to do>` and changes nothing. Read it and do what it says; the codes this file names are the ones you will meet.

| Step (TDD §9) | What | Who | Machine | Needs |
| --- | --- | --- | --- | --- |
| 2 | Cursor token check (hand check 2, Cursor part); write the constant | Owner | Desktop | Cursor, the pair's model, `observe.py` |
| 3 | Build the image; check the second machine: `run --dry-run`, the event log, one bare run and the token read; hand check 3 | Owner | Second | Docker, the pinned Pi Web image, the model host, the Wikipedia copy, the build branch pulled |
| 4 | Move your own installed copy of the skill and hook away | Owner | Both | — |
| 5 | Bare runs on tasks of rising size; hand check 4 before the first research bare run in Cursor; agree the bounds; `check_facts.py` against the Wikipedia copy; `freeze`; commit and pull | Owner | Both (`check_facts.py` on the second machine, `freeze` on the desktop) | The tasks (C-6), `OPENAI_API_KEY` in the shell on the second machine |
| 6 | After the system is built: hand checks 5 and 1; then remove the install again | Owner | Both | The built skill, a Pi Web container you can reach |
| 7 | Tuning runs (one `<out>` per setting), short tests, judged runs, interruption tests; then `score`, `audit`, `results` | Owner | Both | As step 5; `JUDGE_API_KEY` for research scoring in the Pi pair |
| 8 | The release checks: the short tests again and the hand checks again, on the commit to be released | Owner | Both | As step 7 |
| 9 to 11 | Read the record; copy it into the repository; release | Owner | Desktop | — |

## 1. Before you start

Why: a run is refused, or spoiled without a trace, when the machine is not as the runner expects (DD-13, DD-28).

### 1.1 Build the image (second machine, once; DD-28)

Pi Web's own image holds no Python and the engine needs it. Build the image before the network is sealed; the build needs the network. The base is the pinned Pi Web image, named in the comment at the top of `dev/atomic-decompose/trial/Dockerfile.pi-python`.

```
cd dev/atomic-decompose/trial
docker build -f Dockerfile.pi-python --build-arg BASE=<pinned pi-web image> -t pi-web-python:0.22.2 .
cd -
```

Expect: `docker image inspect pi-web-python:0.22.2` prints an id. The tag is your `<image>` from here on, the same in both arms. If the build fails on `apt-get`, the machine has no way to the package mirror: build it where it has one and load the image on the second machine with `docker save` and `docker load`. A new Pi Web version means a new image and, by FR-12, the bare runs made again (section 11.2).

### 1.2 Move your own installed copy out of the way (both machines; DD-13)

A copy of the skill installed for you would be loaded by the bare agent, and beside the trial's own copy in the system arm. `prepare` and `run` refuse with `[installed]` and name the path while one is there. The paths it looks at:

- `~/.agents/skills/atomic-decompose`
- `~/.cursor/skills/atomic-decompose`
- `~/.claude/skills/atomic-decompose` (a link counts)
- `~/.pi/agent/skills/atomic-decompose`
- an entry of ours in `~/.cursor/hooks.json` (one whose command runs `decompose.py hook` or `observe.py`)

Move each folder to a place outside those paths (for example `~/atomic-decompose-installed-copy/`), and take our hooks.json entries out: once the system is built, `python3 <copy>/scripts/decompose.py install cursor --remove`; before that, by hand. On the desktop a copy of 0.5.0 is at `~/.agents/skills/atomic-decompose/` (TDD §9, step 4) and no hook of ours is installed. Note where you put the copy: section 11.1 puts it back.

Expect: a dry run of `prepare` goes through without `[installed]`:

```
python3 dev/atomic-decompose/trial/trial.py prepare --pair cursor --task <task> --arm bare --n 1 --out <out> --dry-run
```

Hand checks 1 and 5 need the user-level install; make them at step 6, then remove the install again before any trial.

### 1.3 The Cursor token check (step 2; DD-15)

Before any Cursor trial, in the desktop app: [Cursor: are a sub-agent's tokens in the `stop` fields? (DD-15)](HAND-CHECKS.md#cursor-are-a-sub-agents-tokens-in-the-stop-fields-dd-15). Its result goes into the constant `CURSOR_STOP_COUNTS_SUBAGENTS` in `trial.py`, and is committed; every Cursor record in which a sub-agent started carries a note until it is.

### 1.4 Where keys go

Two keys, both read from the shell environment and nowhere else:

- `OPENAI_API_KEY`: every Pi `run`, `interrupt` and `short run`, and the `run --dry-run` session check. It is passed to the container by name. When the model host wants no key, set a dummy value: Pi fills `$OPENAI_API_KEY` into the trial's `models.json` and needs it set.
- `JUDGE_API_KEY`: `score` for a research trial in the Pi pair (the key of the model at `--base-url`).

Set them in the shell you run the commands from:

```
export OPENAI_API_KEY=<value>
export JUDGE_API_KEY=<value>
```

Never on a `trial.py` command line, and never in a file in the repository. If you keep them in a file to `source`, keep it outside the repository and delete it after the tests (section 11.1). A missing key is refused with `[key]`.

### 1.5 The trials folder

Pick one `<out>` per settings (section 4) and keep every `<out>` outside the repository. Nothing under `<out>` is committed; for the release the two record files are copied in (section 11.1).

## 2. Checking the second machine (TDD §9, step 3)

Why: nothing of Pi Web was run before the build (TDD §10, TR-1 to TR-3, TR-7). What fails here stops the part of the build its row names. Pull the build branch first, as the earlier test runs did.

### 2.1 `run --dry-run`

Give it every Pi option: the dry run makes a session and needs the model, the Wikipedia copy and the image; `--subagents` is needed in both arms (DD-29). Set `OPENAI_API_KEY` first (section 1.4). At step 3 run the bare arm; the system arm's check needs the built skill and comes at step 6.

```
python3 dev/atomic-decompose/trial/trial.py run --pair pi --task <task> --arm bare --n 1 --out <out> \
  --subagents 0 --base-url <base url> --model <model> --wiki-url <wiki url> --image <image> --dry-run
```

Expect, one line each, in this order: `image <image>: <id>`; `python in the image: yes, Python 3.x`; `model host through the gate: answers`; `Wikipedia copy through the gate: answers`; `sealed, no way out: yes`; `Pi Web routes: answer (Pi Web <version>)`; `new session's model: '<model>', as --model`; `Pi hook loaded: not asked in the bare arm`; then the prompt it would send. No trial is made. What differs:

- `missing on this machine (DD-28)` after the image: section 1.1; every container check then reads `not made`.
- `python in the image: NO`: the image was not built from `Dockerfile.pi-python`.
- `model` or `wiki` `fails:` or `refuses the request (403)`: the gate forwards plain HTTP to the host and port of `--base-url` and `--wiki-url`; both must be `http://` addresses reachable from a container (the gate reaches this machine as `host.docker.internal`). A 403 means the model server rejects a request whose Host header it does not expect; tell the owner.
- `sealed, no way out: no`: the container reached the internet; the network is not sealed. Stop: no run is made until it is.
- `stopped at: [harness] ...`: Pi Web did not start or did not answer `GET /api/sessions` within 90 seconds, or the session was not made. The routes are pinned to Pi Web 0.22.2 (API-11, TR-2); a Pi Web version with other routes means `trial.py` is changed before any run.
- `new session's model: ..., NOT --model`: Pi Web gave the session another model; the trial's `models.json` is not read from the agent folder as expected.

From step 6 on, run it in the system arm too (`--arm system --one-pass always`): `Pi hook loaded: yes, at <time>` says the Pi hook was loaded by the new session (API-12); `NO: ... was not written` means Pi did not load the extension `install pi` wrote.

### 2.2 A Pi Web container you can reach

> **Warning: this container is NOT sealed.** It sits on Docker's default network, so the agent in it can reach the internet, with `OPENAI_API_KEY` in its environment, and Pi Web has no password. It is for the hand checks alone, never for a run that is counted. Publish its port on loopback only (`127.0.0.1:` in front of the port mapping, as below; a mapping without it opens Pi Web on every interface of the machine), keep the prompt to the harmless one the check gives, and remove the container as soon as the check is done.

Three checks need a Pi Web you can talk to in a browser: the event log (2.3), hand check 3 and, at step 6, hand checks 1 and 5 for Pi. `run` seals its container, so make one by hand, outside the sealed network, with the same mounts and environment that `run` uses. Nothing of it is a trial.

1. Make an agent folder and a workspace with `prepare`; `<scratch>` is any folder outside the repository and outside `<out>`:

```
python3 dev/atomic-decompose/trial/trial.py prepare --pair pi --task <task> --arm bare --n 1 --out <scratch> \
  --subagents 2 --base-url <base url> --model <model>
```

Expect: `Trial: <scratch>/pi/<task>/bare-1-1` and `Pi agent folder: <scratch>/pi/<task>/bare-1-1/agent`. The folder holds `agents/settings.json` and `models.json` with `--base-url` written in (not the gate: this container is not sealed, so the address is reached directly). For the system arm, at step 6, use `--arm system --one-pass always`: the skill is copied into `agent/skills/atomic-decompose/`.

2. Start the container and Pi Web in it, as `run` does (`trial.py`, `start_box`):

```
docker run -d --name pi-hand -p 127.0.0.1:30141:30141 \
  -v <scratch>/pi/<task>/bare-1-1/workspace:/work -v <scratch>/pi/<task>/bare-1-1/agent:/agent -w /work \
  -e PI_CODING_AGENT_DIR=/agent -e PI_OFFLINE=1 -e PI_WEB_IDLE_TIMEOUT_MS=0 -e OPENAI_API_KEY \
  <image> sleep infinity
docker exec -d -w /app pi-hand node bin/pi-web.js
```

For the system arm, before the second line: `docker exec pi-hand python3 /agent/skills/atomic-decompose/scripts/decompose.py install pi --agent-dir /agent`.

3. Open `http://127.0.0.1:30141` on that machine and start a session with the provider `trial` and the model. Expect the page. If it does not open, Pi Web may listen on the container's loopback alone (not seen: TR-2). Do not fall back to `--network host` or a wider `-p`: both would open Pi Web to the network. Instead start the container again with `-p 127.0.0.1:30142:30142` added to the `docker run` line above, and inside it forward the container's port 30142 to Pi Web on its loopback with the image's Python (the image holds no `socat`), then open `http://127.0.0.1:30142`:

```
docker exec -d pi-hand python3 -c "import socket, threading; from socketserver import ThreadingTCPServer, BaseRequestHandler
def pipe(a, b):
    try:
        while True:
            d = a.recv(65536)
            if not d: break
            b.sendall(d)
    except OSError: pass
    finally: a.close(); b.close()
class H(BaseRequestHandler):
    def handle(self):
        up = socket.create_connection(('127.0.0.1', 30141))
        t = threading.Thread(target=pipe, args=(up, self.request)); t.start(); pipe(self.request, up); t.join()
ThreadingTCPServer.allow_reuse_address = True
ThreadingTCPServer(('0.0.0.0', 30142), H).serve_forever()"
```

   The forwarder listens on the container's own interfaces only; the host still publishes it on `127.0.0.1` alone.
4. When done: `docker rm -f pi-hand`. The folder under `<scratch>` is not a trial; `results` never reads `<scratch>`.

### 2.3 The event log (TR-1)

Before step 2 of 2.2, copy the logging extension into the agent folder:

```
cp dev/atomic-decompose/trial/pi-event-log.ts <scratch>/pi/<task>/bare-1-1/agent/extensions/
```

Then start the container, open a session, send one short prompt that makes the agent run a shell command ("Run `ls` and tell me what you see"), wait until it rests, and read `<scratch>/pi/<task>/bare-1-1/agent/extensions/pi-event-log.jsonl`.

Expect: a first line `extension_loaded`, then one line per event with `at`, `event` and `session`; among them `agent_before_settle` (with `entries` and `canContinue`), `agent_settled` (with `aborted`), `tool_execution_end` (with `toolName`) and, if you make the context compact, `session_before_compact`. These are the events the Pi hook listens to (API-9). What differs: no file at all means Pi Web loaded no extension from `/agent/extensions/`, and there is no hook in the Pi pair until that is understood (TR-1); a missing or renamed event means a change to the one file `skills/atomic-decompose/hooks/pi-extension.ts`. Tell the owner either way; the build of the Pi hook waits on it.

### 2.4 One bare run and the token read (TR-7)

One real run, sealed, on a tuning task, with sub-agents off, into `<scratch>` so that it is a check and not a measured bare run (`results` reads `<out>` alone; the bare runs proper are section 3):

```
python3 dev/atomic-decompose/trial/trial.py run --pair pi --task <task> --arm bare --n 1 --out <scratch> \
  --subagents 0 --base-url <base url> --model <model> --wiki-url <wiki url> --image <image>
```

Expect: `Pi Web <version> is up in adt-pi-...; sending the prompt`, then `wrote <scratch>/pi/<task>/bare-1-1/trial.json`, with `tokens` a number and `left_out` null. If it prints `Left out: harness failed: ...`, the trial is kept with that reason and the run is made again as `--attempt 2` once the cause is fixed (section 7). Then make hand check 2, Pi part one: [`tokens` equals the session file's sum](HAND-CHECKS.md#pi-part-one-tokens-equals-the-session-files-sum), on that trial.

Also at step 3, with the container of 2.2: [Check 3: sub-agents in Pi Web (US-10.1)](HAND-CHECKS.md#check-3-sub-agents-in-pi-web-us-101).

## 3. Bare runs and fixing the bounds (TDD §9, step 5)

Why: the bare agent is measured first on tasks of rising size, and the result decides whether the project goes on (charter Risk-1); the size bounds are then agreed and frozen (FR-7). Before each batch, say the model, the number of runs and what the result decides, and have it agreed (the repository's `AGENTS.md`).

Before the first bare run of a research task in Cursor: [Check 4: the live web in Cursor (FR-5)](HAND-CHECKS.md#check-4-the-live-web-in-cursor-fr-5).

### 3.1 A bare run, Pi pair

```
python3 dev/atomic-decompose/trial/trial.py run --pair pi --task <task> --arm bare --n <n> --out <out> \
  --subagents <n> --base-url <base url> --model <model> --wiki-url <wiki url> --image <image>
```

Expect: `wrote <out>/pi/<task>/bare-<n>-1/trial.json` with `left_out` null. With which `--subagents` the bare agent is first measured in the Pi pair is your call (TDD §11); a bare run stands only against system runs with sub-agents on or off as its own are (DD-29, section 4). A bare run on a judged task is allowed before `freeze`; a system run is not.

### 3.2 A bare run, Cursor pair

```
python3 dev/atomic-decompose/trial/trial.py prepare --pair cursor --task <task> --arm bare --n <n> --out <out>
```

Expect: `Trial: <out>/cursor/<task>/bare-<n>-1`, `Open this folder in Cursor: <out>/cursor/<task>/bare-<n>-1/workspace`, and the prompt under `Prompt:`. Then: open that folder in the desktop app, start a new chat with the pair's model, paste the printed text, and send nothing else. When the chat rests:

```
python3 dev/atomic-decompose/trial/trial.py collect --pair cursor --task <task> --arm bare --n <n> --out <out>
```

Expect: `wrote <out>/cursor/<task>/bare-<n>-1/trial.json`. `[no-observe]` means the observer logged nothing: the folder opened was not the trial's workspace, or hooks did not run; make the run again, or record why with `--left-out` (section 7). `--model-version <text>` records a version when Cursor's model name is not one.

### 3.3 Check the research facts against the copy (second machine)

Why: a research run is scored against the facts in each task's `parts.json`, written from memory; a wrong fact marks a right answer wrong in both arms, and nobody sees it. Each research task also holds `sources.json`: for every fact, the Wikipedia article that states it and the strings that must be found there. Before `freeze`, on the machine that holds the copy, with `WIKI_URL` set to its address (what `--wiki-url` takes):

```
WIKI_URL=<wiki url> python3 dev/atomic-decompose/trial/check_facts.py
```

Expect: one `summary:` line with, for each research task, how many facts the copy backs and how many it does not, and exit 0. Each fact it does not back is printed above the summary on a line of its own: task, part, the fact, the page, and the strings not found on it, or `page not found` when the copy has no article of that title; then exit 1. `--task <task>` checks one task. Exit 2 with a message means `WIKI_URL` is unset or the copy cannot be read; `sources.json does not match parts.json` is a defect in the repository (the self-test reports it too), not a fact to look at.

With a fact that fails: tell the builder, naming the line. The fact is fixed (the page in the copy says something else, or writes it in another form) or dropped before the freeze, never after: `freeze` records the folder's hash, and a judged task changed after it is refused (FR-7) and can only be replaced whole. Run the check again until it exits 0, then freeze.

### 3.4 Freeze

Bring the bare results to the owner: `score --out <out>` then `results --out <out>` (section 9) list each run with its score; a bare run's `seconds` and `tokens` are in its `trial.json` at once. When the bounds in listed parts are agreed, once, on the desktop:

```
python3 dev/atomic-decompose/trial/trial.py freeze --small <min> <max> --medium <min> <max> --large <min> <max>
```

Expect: `wrote dev/atomic-decompose/tasks/judged.lock.json`. `[bounds]` names a judged task whose listed parts fall outside its size's bounds: change the bounds or the task. `[frozen]` means the record exists already. Commit the file and pull it on the second machine: `prepare` refuses a system run on a judged task with `[not-frozen]` until the record is there, and with `[changed]` when a judged task's folder no longer matches it (FR-7). To replace one judged task later:

```
python3 dev/atomic-decompose/trial/trial.py freeze --replace <old id> <new id> --why "<reason>"
```

Expect: the record gains an entry under `replaced`; every other judged task must still match. Runs of the replaced task are not counted again.

## 4. Tuning runs (TDD §9, step 7; FR-13)

Why: the tuning set chooses `one_pass` and, in the Pi pair, sub-agents on or off; the judged system runs then carry the chosen settings (TDD §5, flow "Run and score the tests", step 10).

The trial path has no part for the settings, so each value gets an `<out>` folder of its own: `<out>-direct`, `<out>-size`, `<out>-always`, and in the Pi pair each of those with sub-agents on and off. The bare runs of the tuning tasks are made once in the Cursor pair, in one of those folders; in the Pi pair once with sub-agents on, in a folder whose system runs have them on, and once with them off, in a folder whose system runs have them off (DD-29). `results --bare <dir>` reads a folder's bare runs for the others (section 9.3).

A tuning system run, Pi:

```
python3 dev/atomic-decompose/trial/trial.py run --pair pi --task <task> --arm system --n <n> --out <out> \
  --one-pass <one_pass> --subagents <n> --base-url <base url> --model <model> --wiki-url <wiki url> --image <image>
```

Cursor: `prepare` with `--arm system --one-pass <one_pass>` and, when the system is to hand parts to sub-agents, `--subagents <n>`; then the chat; then `collect` as in 3.2. Expect as in section 3; the system arm also copies the skill into the trial and installs the hook there (`copied ... to ...`, `ran install ...`). `[not-frozen]` or `[changed]`: section 3.4. In the Cursor pair `--subagents` belongs to the system arm alone (`[usage]` in the bare arm).

On the first system run of the tuning set in the Pi pair, and again on the first whose session file holds a `compaction` entry: [Pi, part two: the report's figure](HAND-CHECKS.md#pi-part-two-the-reports-figure).

After the tuning runs and the short tests, and before the judged runs, read the transcripts for lines that begin `ERROR [`: refusals the model earned by not keeping the engine's formats (TDD §10, TR-9). The wording of the skill may change for them; the formats may not. The first tuning run of the largest task in each pair also answers whether the harness keeps sending the agent back over hours (TDD §11).

## 5. Short tests (FR-15, DM-16)

Why: four pass-or-fail tests of the method, run with `one_pass` = `always` and the other settings as chosen under FR-13, once in each pair, before the judged runs and again at release. The folders are `dev/atomic-decompose/trial/short/<test>/`; `<test>` is `skill`, `ask`, `surprise` or `park`. The results go under `<out>/short/<pair>/<test>-<k>/`, which `score` and `audit` never read.

Pi:

```
python3 dev/atomic-decompose/trial/trial.py short run --pair pi --test <test> --out <out> \
  --subagents <n> --base-url <base url> --model <model> --wiki-url <wiki url> --image <image>
```

Expect: `wrote <out>/short/pi/<test>-1/short.json` and a line `<test>: PASS: <the line of the store the reading rests on>` or `<test>: FAIL: <what was missing>`.

Cursor:

```
python3 dev/atomic-decompose/trial/trial.py short prepare --pair cursor --test <test> --out <out> --subagents <n>
```

Open the printed folder, new chat, paste the text, send nothing else; when the chat rests:

```
python3 dev/atomic-decompose/trial/trial.py short collect --pair cursor --test <test> --out <out>
```

Expect: the same PASS or FAIL line. What each reading looks for: `skill`, a brief names the planted skill; `ask`, an `ask` part exists and the run is `waiting`; `surprise`, the log holds a `hold` and after it `plan_changed` or `plan_stands`; `park`, a found entry is `parked`. A test with no store fails with that as what was seen. A fail is a result and goes into the record. A test the harness or the machine failed (`FAIL: left out: harness failed ...`) is made again as the next `--attempt <k>`; `results` reads the highest attempt of each test.

## 6. Judged runs (TDD §9, step 7; FR-3)

Why: the judged set, two arms by two runs, in both pairs, with the settings chosen under FR-13. 2 kinds by 3 sizes by 3 tasks by 2 arms by 2 runs is 72 runs in each pair. Before the batch: the model, the count and what the result decides, agreed.

Before the first run with the system in each harness (step 6), with the skill installed for the user: [Check 5: the harness loaded the hook (FR-17)](HAND-CHECKS.md#check-5-the-harness-loaded-the-hook-fr-17), then [Check 1: the agent is sent back (US-1.2)](HAND-CHECKS.md#check-1-the-agent-is-sent-back-us-12); then remove the install again (section 1.2). A change to the system after the judged runs means the judged system runs are made again (TDD §9, step 8).

Pi, each task, each arm, `--n 1` then `--n 2`:

```
python3 dev/atomic-decompose/trial/trial.py run --pair pi --task <task> --arm system --n <n> --out <out> \
  --one-pass <one_pass> --subagents <n> --base-url <base url> --model <model> --wiki-url <wiki url> --image <image>
python3 dev/atomic-decompose/trial/trial.py run --pair pi --task <task> --arm bare --n <n> --out <out> \
  --subagents <n> --base-url <base url> --model <model> --wiki-url <wiki url> --image <image>
```

Expect: `wrote <out>/pi/<task>/<arm>-<n>-1/trial.json`, `left_out` null, `ended_with_report` true or false in the system arm. `[exists]`: the trial folder is there already; a run made again is the next `--attempt`. `[changed]`: a judged task's folder was edited after `freeze`; put it back or `freeze --replace`. Both arms must carry the same `--subagents` (DD-29).

Cursor, each task, each arm, each `n`: `prepare` (system: `--arm system --one-pass <one_pass>`, with `--subagents <n>` when the system hands parts to sub-agents; bare: `--arm bare`), the chat, `collect`, as in 3.2 and 4. Start a new chat for each run and send nothing but the printed text.

## 7. A run that will not stop, and a run the harness failed (FR-11)

Why: a run the owner ends is scored as it stands; a run the harness, the machine or the web failed is left out and made again.

A Pi run that will not stop: in another terminal, on the same machine, with the same options that name the trial:

```
python3 dev/atomic-decompose/trial/trial.py cut --pair pi --task <task> --arm <arm> --n <n> --out <out>
```

Expect: `wrote <out>/pi/<task>/<arm>-<n>-1/cut`; within a second or two the waiting `run` ends the container, saves what the run left and writes `trial.json` with `cut_off` true and `left_out` null. `[no-trial]`: no such folder yet, or another attempt; `[collected]`: the run has ended already. For the interruption test's trial add `--interrupt` (the folder is `interrupt-<k>`). A Cursor run that will not stop: stop the chat in the app, then:

```
python3 dev/atomic-decompose/trial/trial.py collect --pair cursor --task <task> --arm <arm> --n <n> --out <out> --cut-off
```

A run the harness or the machine failed: Pi `run` records it itself (`Left out: harness failed: ...`, `left_out` set, nothing more to do). Cursor, when the app, the machine or the web failed the run:

```
python3 dev/atomic-decompose/trial/trial.py collect --pair cursor --task <task> --arm <arm> --n <n> --out <out> --left-out "<reason>"
```

Then make the run again as the next attempt, `--attempt <k>`, with the same other options (`prepare`, `run`, `short run` and `interrupt` all take it); the left-out trial stays and is listed in the record as left out. `collect` on a trial that holds `trial.json` already is refused with `[collected]`: one folder, one record.

## 8. Interruption tests (FR-14; TDD §5, step 6)

Why: the system must carry on after the harness dies mid-run without losing finished work (NFR-6). One trial for each kind of task (code, research) in each pair, on the tuning set's task of the largest size, with the chosen `--subagents`; `interrupt` sets `one_pass` to `always` itself and takes no `--one-pass`. A judged task is refused (`[judged]`). Rehearse once first on W-1 in the Pi pair (TDD §8, reference workloads); its trial is read by `audit` like the others and does not count for FR-14.

Pi:

```
python3 dev/atomic-decompose/trial/trial.py interrupt --pair pi --task <task> --out <out> \
  --subagents <n> --base-url <base url> --model <model> --wiki-url <wiki url> --image <image>
```

Expect: `the moment came at <time>: state.json copied to .../interrupt-1/state-at-kill.json`, then `the harness was ended and started again on the same workspace; sending the same text to a new session`, then `wrote <out>/pi/<task>/interrupt-1/trial.json` with `interrupt` true and `interrupted_at` set. If instead it prints `The run settled before the moment came. The next attempt: ...`, the trial is recorded as not interrupted and left out; whether to try again is your call, and the printed command is the next attempt.

Cursor:

```
python3 dev/atomic-decompose/trial/trial.py interrupt --pair cursor --task <task> --out <out> --subagents <n>
```

Expect: the folder and the text as `prepare` prints them, then `Watching the store for the moment ...`. Open the folder, new chat, paste, send nothing else. When it prints `Close the Cursor app now. ...`, close the app, open it again, open the same folder, start a new chat with the same model, paste the same text, and press Enter in the terminal when that chat is at rest. It then collects the trial. If the first chat rests before the moment, press Enter: the trial is written as not interrupted. A Cursor interruption trial that will not stop in its second chat: stop the chat and press Enter; it is collected as it stands.

A Pi interruption trial that will not stop (its second session neither settles nor fails): end it cleanly with `cut --interrupt`, which targets `interrupt-<k>` instead of `<arm>-<n>-<k>` (`--arm` and `--n` are required by the parser but not read); the waiting `interrupt` then ends the container and writes the trial with `cut_off` true, and it is listed as not interrupted:

```
python3 dev/atomic-decompose/trial/trial.py cut --pair pi --task <task> --arm system --n 1 --out <out> --interrupt
```

After each interruption test run `audit` (section 9.2): the NFR-6 finding of a kind reads "not tested" until a trial of that kind was interrupted.

## 9. Score, audit, results

Why: in this order, because `results` reads the scores and the audit, and warns when a trial is newer than the audit it reads.

### 9.1 Score (API-13, step 7)

```
python3 dev/atomic-decompose/trial/trial.py score --out <out>
```

Expect: one line per trial: `wrote .../score.json: score <0-100>`; `left out (...), not scored`; `score.json is there, kept` (move it away to score again); `no trial.json, not scored` (a folder `run` or `collect` did not finish: a Cursor trial not yet collected). Code trials are scored by their hidden tests, on this machine for Cursor and inside the trial's recorded image for Pi (an image the machine no longer holds marks the parts `not scored`). Research trials in the Pi pair need the pair's model and `JUDGE_API_KEY` in the shell:

```
python3 dev/atomic-decompose/trial/trial.py score --out <out> --pair pi --base-url <base url> --model <model>
```

Research trials in the Cursor pair are scored in two calls, by hand: section 10. Score on the machine that holds `<out>`; a Pi trial's scoring runs its image, so score the Pi pair on the second machine.

### 9.2 Audit (step 8; NFR-3 to NFR-6)

On the machine the runs were made on, after the judged runs and after each interruption test:

```
python3 dev/atomic-decompose/trial/trial.py audit --out <out>
```

Expect: `wrote <out>/<pair>/audit.json: <n> finding(s), <n> listed apart, <n> with no store`. A finding against NFR-3 to NFR-6 is a result and goes into the record; read each with its `seen`. Listed apart: a check command that could not start (among them an image the machine no longer holds), an `ask` part, and under NFR-6 a part that moved for a reason the log gives. `no_store`: a system run with no saved store (section 9.3). `[workspace-saved]`: an earlier audit stopped half-way on a Cursor trial; the message says which folder to rename back by hand. The audit runs saved check commands, so run it only on trial folders you made.

### 9.3 Results (step 10; DM-15)

```
python3 dev/atomic-decompose/trial/trial.py results --out <out>
```

For the tuning folders, with the bare runs read from the folder that holds them (repeatable):

```
python3 dev/atomic-decompose/trial/trial.py results --out <out> --bare <other out>
```

Expect: `wrote <out>/<pair>/results.json` and `results.md` for each pair with trials. Read `results.md`; from the second machine, paste its text to whoever helps read it. A trial folder that cannot be read (`trial.json` missing or not DM-12; `score.json` missing on a counted trial) is named on standard error, exits with `[unreadable]`, and no record is written: run `score` for it, or `collect` it, or move the folder away.

What the record's flags mean, and what to do:

| Flag | Means | Do |
| --- | --- | --- |
| `stale_audit` true (and a warning printed) | A trial is newer than `audit.json` | Run `audit` again, then `results` again |
| `audit` reads "not audited" | No `audit.json` for the pair | Run `audit` |
| a cell's `versions_differ` true | Its counted runs do not all carry the same model and harness versions (Pi: and the same image) | A version changed between runs: the bare runs in `make_again` are made again under the new version (FR-12), as the next `--attempt` |
| a cell's `commits_differ` true | Its system runs come from different commits of the skill | The system changed mid-batch: the judged system runs are made again on one commit (TDD §9, step 8) |
| a cell's `arms_differ` true (Pi) | A counted bare run has sub-agents on where the system runs have them off, or the reverse (DD-29) | Make the bare runs in `make_again` again with the system runs' `--subagents` |
| `settings_differ` true | The counted system runs do not all carry the same `{one_pass, subagents}` | Pick the settings and make the odd runs again; a judged `<out>` holds one setting |
| a cell's `short` true | A task has fewer than two counted runs for an arm | Make the missing runs; a left-out run does not count |
| `no_store` lists a trial | A system run saved no store, or a store with no run while `one_pass` is not true | Read the transcript: the agent did not use the system. It stays counted with its score; `ended_with_report` is null |
| `not_fully_scored` lists a trial | A research part was `not scored` after two replies that were not the asked JSON | Move its `score.json` away (Cursor: also its `<label>.reply.md` and `<label>.again` under `research-prompts/`) and score again, or leave it: the part counts as no |
| `left_out` lists a trial | Left out with the reason | The next attempt should be there; if not, make it |
| a cell's `no_run_started` above 0 | System runs in which the agent did the task in one pass | Nothing: it is counted in the share's total and listed apart (FR-9) |

## 10. Scoring research in the Cursor pair (API-13)

Why: the Cursor pair's judge is the pair's model in a new chat; `score` writes the prompt and reads your reply.

1. Run `score --out <out> --pair cursor`. For each research trial without a score it writes `<out>/cursor/research-prompts/<label>.md` and says so; `<label>` is blind (`run-<6 hex>`) and the file holds neither the arm nor the trial path. `labels.json` beside them maps labels to trials: do not open it while judging.
2. For each prompt file: start a new chat with the pair's model, paste the file's whole text, send nothing else, and save the reply's text as `<out>/cursor/research-prompts/<label>.reply.md`.
3. Run `score --out <out> --pair cursor` again. Expect `wrote .../score.json: score <n>` for each trial whose reply is there; `waiting for the reply file ...` for the rest.
4. A reply that is not the asked JSON prints `... is not the asked JSON: ask once more in a new chat ...` and writes `<label>.again`: do step 2 once more for that label, saving over the reply file, then step 3. A second bad reply marks every part of that trial `not scored` and the trial appears in `not_fully_scored`.

## 11. After the tests

### 11.1 Putting things back

1. Put your installed copy of the skill back where you took it from (section 1.2), and `install cursor` or `install pi` again if you use the hook yourself.
2. If you kept the keys in a file to `source`, delete it. Unset them in the shell: `unset OPENAI_API_KEY JUDGE_API_KEY`.
3. For the release (TDD §9, before step 10): copy `<out>/<pair>/results.json` and `results.md` of the judged `<out>` to `dev/atomic-decompose/results/<pair>/` on the build branch, and commit them. The trial folders stay outside the repository.
4. Remove the hand containers (`docker rm -f pi-hand`) and the `<scratch>` folders; the sealed networks and gates `run` makes (`adt-net-*`, `adt-gate-*`) are removed by `run` itself; `docker network ls` and `docker ps -a` show any left by a killed `run`, to remove by hand.

### 11.2 Standing duties (TDD §9, operations)

- When a model or a harness changes version: the bare runs are made again (FR-12; `results` marks the cell `versions_differ` and lists them), and the hand checks are followed again (`HAND-CHECKS.md`).
- Before each batch in the Pi pair: `run --dry-run` (section 2.1), which names what is missing of the image, Python, the model host, the Wikipedia copy, the routes and, in the system arm, the hook (API-11; TDD §10, TR-2).
- `freeze` is run once; again only through `--replace` when a judged task is replaced.
- `audit` after the judged runs and after each interruption test; `results` after each batch and once for the release.

## 12. What has never been run against a real container or Pi Web

Everything below was read in the vendors' documents and source and tested against a fake container engine in the self-test, and not seen running (TDD §10). The first use of each step named may need a fix in `trial.py`; stop at the first line that reads otherwise than section 2 expects and report it.

- TR-1: that Pi Web loads an extension from the agent folder and fires `agent_before_settle`, `agent_settled`, `tool_execution_end` and `session_before_compact` (section 2.3; hand check 5 for Pi).
- TR-2: that Pi Web 0.22.2 answers the routes `trial.py` uses: `POST /api/agent/new`, `GET /api/agent/<id>/events`, `POST /api/agent/<id>`, `GET /api/sessions`, `GET /api/sessions/<id>?tail=1000`; that a session is made with `provider` `trial` and the model of `--model`; that the stream ends a run with `agent_settled` and no `subagentsActive`; that Pi Web listens where `-p 127.0.0.1:30141:30141` reaches it (sections 2.1, 2.2).
- TR-3: that the image built from `Dockerfile.pi-python` starts on the sealed network, that Pi Web starts in it as `node bin/pi-web.js` from `/app`, and that the gate's forwarding reaches the model host and the Wikipedia copy (sections 1.1, 2.1).
- TR-4: that the `Agent` tool is there exactly when `builtInEnabled` is true in `agents/settings.json` of the trial's agent folder, and that a call not started in the background waits for the child (hand check 3).
- TR-7, Pi: that the session file written by the pinned Pi Web holds `usage` where `session-stats.ts` reads it, and that `GET /api/sessions/<id>` returns `stats.tokens` as `trial.py` sums it (hand check 2, Pi parts). TR-7, Cursor: whether a sub-agent's tokens are in the `stop` fields (hand check 2, Cursor part).
- TR-6: that Cursor reads `~/.cursor/hooks.json` on the owner's account and takes a `followup_message` from it (hand checks 1 and 5).
- `cut`: the waiting `run` was shown to see the `cut` file and collect with `cut_off` true against a fake stream only (self-test); the container's end on a real `docker rm -f` was not seen.
- `interrupt` in the Pi pair: ending one container and starting another on the same workspace was run against the fake engine alone.
- `score` and `audit` inside the recorded image (`docker run --network none` with the saved workspace mounted at `/work`): run against the fake engine alone.
