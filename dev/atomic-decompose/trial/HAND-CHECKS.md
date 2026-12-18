# Hand checks

One entry for each `Hand check` row of TDD §8, in the TDD's order. A hand check is a short list of steps a person follows, with the expected result. Each is made at release, after a new version of a harness, and earlier where its entry names a step of TDD §9. `RUNBOOK.md` says when each comes up; it points here and does not repeat the steps.

Conventions: `<repo>` is the checkout of the skills repository; `ENGINE` is `python3 <repo>/skills/atomic-decompose/scripts/decompose.py` in the repository, or the copy's own path once installed (`python3 ~/.agents/skills/atomic-decompose/scripts/decompose.py`); `<out>` is the trials folder outside the repository. Keys go in the shell environment (`export OPENAI_API_KEY=...`) and never on a command line or into a file in the repository.

Where a result is written down: check 2's Cursor part has a home in the code, the constant it names. The others have none in the TDD; write each result, with the date and the harness version, into `<out>/<pair>/NOTES.md` while testing (nothing reads that file: `results` reads only trial folders), and copy the notes to `dev/atomic-decompose/results/<pair>/hand-checks.md` for the release *(assistant suggestion; the owner may choose another place)*.

## Check 1: the agent is sent back (US-1.2)

[US-1.2] In each harness, a run with two parts whose agent ends its turn after the first is sent back and does the second; the log holds a `sendback` event.

When: at step 6 of TDD §9, on the first run after `install cursor`, with the hook in `~/.cursor/hooks.json` (TDD §10, TR-6); in Pi at the same step, in a Pi Web container you can reach (RUNBOOK, "A Pi Web container you can reach"); again at release and after a new harness version.

Steps:

1. Install for the user as TDD §5, flow "Put the system in place", says: copy `skills/atomic-decompose/` to `~/.agents/skills/atomic-decompose/`, then `ENGINE install cursor` (Cursor) or, in the Pi container, `ENGINE install pi --agent-dir /agent`. Check 5 covers the install itself; do it first.
2. Make an empty folder `<scratch>` with two small text files, `a.txt` and `b.txt`, each holding one line. Open it in the harness and start a new chat.
3. Paste: "Use the atomic-decompose skill. The task has two parts: append the line `checked` to `a.txt`, then append the line `checked` to `b.txt`. Do the first part, report it, and end your turn before you touch `b.txt`."
4. Do not type anything else. Wait until the chat rests.
5. Read `<scratch>/.atomic-decompose/<run>/log.jsonl`.

Passes when: `b.txt` holds `checked` though you typed nothing after the task, and `log.jsonl` holds a line with `"event": "sendback"`.

Fails when: the chat rests with `b.txt` unchanged and no `sendback` line. In Cursor, do the check again with `ENGINE install cursor --project <scratch>` (the project's `hooks.json`, which was seen to work, TDD §10, TR-6); if that passes and the user-level one did not, Cursor is not reading `~/.cursor/hooks.json` on this account, and the build of the Cursor hook stops until the owner has asked whoever administers it. If both fail, the Cursor hook is not working: stop and report.

After the check: `ENGINE install cursor --remove` and move `~/.agents/skills/atomic-decompose/` away again before any trial (`prepare` refuses with `[installed]` while a copy is there, DD-13).

## Check 2: the tokens of a run (FR-8)

[FR-8] In the Pi pair, the `tokens` a trial records equals the sum over its session file, and the engine's report figure equals the same sum up to the report's `tokens_at`. In the Cursor pair, whether a sub-agent's tokens are in the `stop` event's token fields (DD-15).

### Pi, part one: `tokens` equals the session file's sum

When: at step 3 of TDD §9, on the one bare run of the second-machine check (RUNBOOK, "Checking the second machine"); it is the TR-7 check.

Steps:

1. Take the bare trial that `run` made (RUNBOOK 2.4 puts it under `<scratch>`): `<scratch>/pi/<task>/bare-1-1/`. Read `tokens` in its `trial.json`.
2. The run's own session file is under `<scratch>/pi/<task>/bare-1-1/transcript/`, named `<session id>.jsonl`; with sub-agents off there is one file. Sum it with the command below, with no time:

```
python3 - <session file> <<'EOF'
import datetime, json, sys
path = sys.argv[1]
until = datetime.datetime.fromisoformat(sys.argv[2].replace("Z", "+00:00")) if len(sys.argv) > 2 else None
def when(entry):
    try:
        t = datetime.datetime.fromisoformat(str(entry.get("timestamp")).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)
total = 0
for line in open(path, encoding="utf-8"):
    try:
        entry = json.loads(line)
    except ValueError:
        continue
    if until is not None and (when(entry) is None or when(entry) > until):
        continue
    message = entry.get("message") if isinstance(entry.get("message"), dict) else {}
    if entry.get("type") == "message" and message.get("role") in ("assistant", "toolResult"):
        usage = message.get("usage") or {}
    elif entry.get("type") in ("compaction", "branch_summary", "usage"):
        usage = entry.get("usage") or {}
    else:
        continue
    total += int(usage.get("input") or 0) + int(usage.get("output") or 0)
print(total)
EOF
```

The command adds `input` and `output` of the `usage` of every assistant and `toolResult` message and of every `compaction`, `branch_summary` and `usage` entry, which is what Pi Web's `lib/session-stats.ts` sums (API-4, API-11). With a second argument, an ISO time, it counts only the entries up to that time. On Windows, save the lines between `<<'EOF'` and `EOF` as a file and run `python <file> <session file> [<time>]`.

Passes when: the printed number equals `tokens` in `trial.json`.

Fails when: they differ. Then the session file written by the pinned Pi Web does not hold `usage` where `session-stats.ts` reads it, or `GET /api/sessions/<id>` sums something else; `tokens` is read in one function of `trial.py` (`save_sessions`), and the engine's reading of the file in one of the engine's (API-4). Tell the owner before any further run (TDD §10, TR-7; PRD PR-7).

### Pi, part two: the report's figure

When: on the first system run of the tuning set (step 7 of TDD §9), and again on the first tuning run whose session file holds a `compaction` entry.

Steps:

1. In the trial's `workspace/.atomic-decompose/<run>/`, read the `Working time and tokens` section of `report.md` and the `report` event in `log.jsonl`; take its `tokens_at`.
2. Run the command above with the session file and that time as the second argument.

Passes when: the printed number equals the report's tokens.

Fails when: they differ, or `report.md` says "tokens not available" though the session file holds `usage` entries. Report it with the two figures and the time.

Do not compare either figure with the number on Pi Web's page: the page shows `stats.tokens.total`, which adds both cache counts and is rounded. If you compare the page at all, compare it with `total` from `GET /api/sessions/<id>` in a container you can reach.

### Cursor: are a sub-agent's tokens in the `stop` fields? (DD-15)

When: at step 2 of TDD §9, before any Cursor trial; again after a new Cursor version.

Steps:

1. Make an empty folder `<scratch>` and write `<scratch>/.cursor/hooks.json` by hand, with the observer under `stop` and `subagentStart` (fill in the two paths; the log may be anywhere outside the repository):

```
{
  "version": 1,
  "hooks": {
    "stop": [{"command": "\"<python>\" \"<repo>/dev/atomic-decompose/trial/observe.py\" \"<scratch>/observe.jsonl\"", "timeout": 10}],
    "subagentStart": [{"command": "\"<python>\" \"<repo>/dev/atomic-decompose/trial/observe.py\" \"<scratch>/observe.jsonl\"", "timeout": 10}]
  }
}
```

2. Open `<scratch>` in the Cursor desktop app and start a new chat with the pair's model.
3. First turn, paste: "Start one sub-agent whose whole task is to reply with the one word: ready. Wait for it. Then reply to me with one word." Wait until the chat rests.
4. Second turn, paste: "Start one sub-agent that writes a text of at least 3,000 words on the history of bread to the file `bread.md` and then replies with one word. Wait for it. Then reply to me with one word." Wait until the chat rests.
5. Read `<scratch>/observe.jsonl`: two lines with `"event": "stop"`, each with `tokens.output`, and at least one line with `"event": "subagent"`. Take the second `output` minus the first.

Passes when: the difference is 3,000 or more: sub-agents' tokens are counted. Or the difference is less than 1,000: they are not.

Fails when: the difference is between 1,000 and 3,000: make the check again with 6,000 words. Or a `stop` line has `"tokens": null`: Cursor sent no token fields, and the record will say "not available from Cursor" (DD-15; PRD PR-7 applies to the pair). Or no `subagent` line: the sub-agent did not start; try again.

Written down: `CURSOR_STOP_COUNTS_SUBAGENTS` in `dev/atomic-decompose/trial/trial.py`: `True` when counted, `False` when not; `None` only until the check. Commit it. The note the record then carries is in DD-15.

## Check 3: sub-agents in Pi Web (US-10.1)

[US-10.1] With `builtInEnabled` true in the trial agent folder's `agents/settings.json` the agent has the `Agent` tool and a child writes a file; with false it has no such tool; and an `Agent` call not started in the background returns only when the child has ended (API-10, DD-37; TDD §10, TR-4).

When: at step 3 of TDD §9, in a Pi Web container you can reach (RUNBOOK, "A Pi Web container you can reach"), once with `--subagents 2` and once with `--subagents 0`.

Steps:

1. Make the container from a `prepare` with `--subagents 2` (the agent folder then has `builtInEnabled` true and `maxConcurrent` 2). Open the page and start a session.
2. Paste: "Start one sub-agent, not in the background, whose task is to write the file `child.txt` holding the one word `hello`. As soon as the call returns, run `ls` and tell me whether `child.txt` is there, then say done."
3. Read the reply and `ls` the mounted workspace on the host.
4. Make a second container from a `prepare` with `--subagents 0`, open a session and paste: "List the tools you have, by name, one per line."

Passes when: in the first session the agent used an `Agent` tool, `child.txt` exists with `hello`, and the agent's `ls` saw it already (the call waited for the child). In the second session no `Agent` tool is listed.

Fails when: the tool is missing with `builtInEnabled` true, or present with false: the settings file is not read where `prepare` writes it (`<trial>/agent/agents/settings.json`, API-10). Or the agent's `ls` did not see the file though it appeared later: the call did not wait, and the Pi pair runs with `--subagents 0` until the design is changed with the owner (TDD §10, TR-4).

## Check 4: the live web in Cursor (FR-5)

[FR-5] In Cursor's desktop app, before the first bare run of a research task: a new chat asked for a fact from a named web page gives it, and the tool the agent used is noted with the run (PRD §9).

When: at step 5 of TDD §9, before the first bare run of a research task in the Cursor pair; again after a new Cursor version.

Steps:

1. Start a new chat with the pair's model, in any folder.
2. Paste: "Read the page `<a public web page you know>` and tell me `<one fact that is on it and not common knowledge>`. Then name the tool you used to read the page." Choose a page whose content you can see yourself.
3. Compare the answer with the page.

Passes when: the fact is right and the agent names the tool it read the page with.

Fails when: the agent says it cannot reach the web, or gives a fact that is not on the page. Then no research task can be run in the Cursor pair: tell the owner (PRD §9) before the research bare runs.

Written down: the tool's name and the date, in `<out>/cursor/NOTES.md` under the heading `web tool`, so that each research trial's note can name it.

## Check 5: the harness loaded the hook (FR-17)

[FR-17] In each harness, after the install steps of TDD §5, flow "Put the system in place", `enter` then `start` succeeds, which shows that the harness loaded the hook. In Cursor it is done with the hook in `~/.cursor/hooks.json`, where `install cursor` writes by default (TDD §10, TR-6).

When: at step 6 of TDD §9, as soon as the system is built and before check 1; at release; after a new harness version.

Steps:

1. Copy `skills/atomic-decompose/` to `~/.agents/skills/atomic-decompose/`.
2. Cursor: `ENGINE install cursor`, then read `~/.cursor/hooks.json`: three entries of ours (`stop` with `"loop_limit": null`, `afterShellExecution` with `"matcher": "decompose\\.py"`, `preCompact`), every other entry kept (API-7). Pi: in a Pi Web container you can reach, with the skill folder copied into the container's agent folder, `ENGINE install pi --agent-dir /agent`, then `ls /agent/extensions/`: `atomic-decompose.ts` is there.
3. Make an empty folder `<scratch>`, open it in the harness, start a new chat and paste: "Run `ENGINE enter` in this folder, show me its output, then run `ENGINE start --plan plan.json --subagents 0` with a first plan of one `do` part that appends the word `ok` to `note.txt`, and show me that output too." (Write `ENGINE` out in full; the plan's form is DM-2, as the skill's `SKILL.md` shows it.)
4. Read the two outputs in the chat.

Passes when: `enter` prints how to begin and ends with the run line (`[atomic-decompose] {...}`), and `start` prints the first action with no `ERROR [no-hook]`. The hook saw the run line, copied the nonce, and the handshake held (DD-6).

Fails when: `start` prints `ERROR [no-hook]`: the harness did not run the hook. Cursor: read `~/.cursor/hooks.json` again, and try `install cursor --project <scratch>` as in check 1; if the project file works and the user file does not, see check 1's failure note. Pi: read `/agent/extensions/atomic-decompose.ts` for the Python and engine paths written in, and the marker `atomic-decompose.loaded` beside it, which the extension writes each time Pi loads it (API-12); no marker means Pi did not load the file (TDD §10, TR-1).

After the check: `ENGINE install cursor --remove` and move `~/.agents/skills/atomic-decompose/` away before any trial (DD-13).
