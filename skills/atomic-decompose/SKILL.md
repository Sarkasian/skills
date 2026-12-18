---
name: atomic-decompose
description: "Carries work too large for one pass through as a plan of small checked tasks saved on disk, so nothing is skipped and the work survives a context refresh. Use when work has many parts that each need judgement, will outlast one context, or is to be planned, checked or tracked part by part; or to resume .atomic-decompose/. Not for a job that fits one pass, or one edit, fix, fact or summary."
license: MIT
metadata:
  version: 0.10.0
---
# Atomic Decompose

You work a large request as a tree of questions: split it, do the parts, judge each result as it comes in, change the tree by what you learn, and pull the parts back together into the answer. The script keeps the tree on disk, tells you the next step, runs each check and remembers every result. `ad` is `python3 <dir>/scripts/decompose.py`, where `<dir>` is this file's folder. The script never changes your files.

If the request is one task you can do and check in one sitting, do it directly without this skill.

## Continuing a task

After a context refresh, or in a new session where `<workspace>/.atomic-decompose/` exists: run `ad status` in the workspace, then `ad next`. Do not plan again and do not redo a node that is done.

## 1. Look, then write the first level

Take a first look before you plan: read the request line by line, and open what it points at (the main source, the folder, the specification) far enough to see what the subject consists of. A plan written from memory names only the parts everyone knows.

Then write the first level of the tree only, as a JSON file:

```json
{"question": "What should we know about the reminder service before we replace it?",
 "deliverable": "docs/reminders.md",
 "context": "The code is in billing/. Run tests with python3 -m pytest -q --timeout=60.",
 "nodes": [
  {"id": "1", "title": "Look: what the service consists of",
   "goal": "Read billing/reminder.py and what it imports. List each rule, each template and each outside system it talks to.",
   "check": ["lists the rules, templates and outside systems", "names the file and line of each"]},
  {"id": "2", "title": "Each part the look found", "kind": "split", "depends": ["1"],
   "goal": "What does each rule, template and outside system do, and what depends on it?"},
  {"id": "3", "title": "Tests: what is covered",
   "goal": "...", "check_cmd": "python3 -m pytest tests/test_reminder.py -q --timeout=60"},
  {"id": "4", "title": "Owner: the date of the switch", "kind": "ask",
   "goal": "On which date does the old service stop?"}]}
```

- **`question`**: the one question the finished work answers. **`deliverable`**: the one file the job asks for at the end, where there is one; it is finished last, when the whole is pulled together.
- **The parts of a level do not overlap, and together they answer the question above them: nothing is missing.** Lay out the whole breadth of the request: every part it names, and every part it needs but does not name.
- **Three kinds of node.**
  - `do` (the default) is atomic: one outcome, small enough for one sitting, with a `goal` that can be read alone and a check.
  - `split` is a part that is too big, or whose own parts you cannot know yet. Its `goal` is the question its parts will answer; `depends` names the node that finds out what the parts are. You write its parts later, when the script asks. Do not guess them now.
  - `ask` is a question only the user can answer. Only the nodes that depend on it wait for the answer.
- **Every `do` node has a check.** `check_cmd` is one command that fails while the work is missing or wrong and that ends by itself (give a test run a timeout; the limit is 600 seconds). For research and writing, `check` is a list of points the result is judged by. A check covers the node's whole goal; where the job comes with tests or a specification, the check runs or cites those.
- **`context`**: what every node has to know and cannot guess: the tools to use, limits, where things are. Every brief carries it.
- **`depends`** lists the nodes of the same level whose results a node needs.
- Optional: `files` (the files the node may change), `assumes`, `skill` (a skill the node follows), and at the top `methods` (skills the whole job follows).

## 2. Run it

```
ad start --root <workspace> --plan <file>
```

Every command prints the command to run after it; run that. `ad next` prints one action and what to do. The actions:

- **`challenge`**: a new level, before its nodes start. One pass: what is missing from this split, and what overlaps? Correct `plan.json` and run `ad plan`, or run `ad plan --stands`.
- **`do`**: do what the brief says, no more. Write the response file it names with five headings: `Result`, `Evidence`, `Not as expected`, `Needs`, `Follow up`. Be honest in the last three: what contradicted the brief, what you could not find out, and under `Follow up`, one per line, each name, event, cause or part that came up and that no node covers. Then `ad done <id>`. A node has two tries; never change a check so that it passes.
- **`reassess`**: a result came in that you have to judge before anything else is done. Score each follow-up it lists with `ad score F1=7 F2=3 --why "<reason>"`: at the threshold or above the script adds a node for it and it is done before its level is closed; below, it is parked for the user. Score what the answer needs, not what ends the task sooner. Where a node reported something unexpected or missing, or failed its check twice, change the plan as the action says.
- **`split`**: the results a `split` node waited for are in. Read them, and write its parts into `plan.json` with `"parent": "<id>"`, from what the results say.
- **`synthesise`**: every part of a level is finished. Read the results and answer the level's question from them. If they do not answer it in full, add nodes and go on. Otherwise write the answer and run `ad done <id>`; the checks of the level run again, so that a later node has not broken an earlier one.
- **`ask`** / **`wait`**: put the question to the user; go on with the work that does not need the answer.
- **`report`**: the top question is answered. Give the user the answer, say plainly what was not finished, and offer the parked follow-ups.

## Sub-agents

If your harness can start sub-agents, run `ad next --many 3` wherever this file says `ad next`. It hands out up to that many `do` nodes that do not need each other, with the sentence to give each sub-agent. A sub-agent sees only its brief and runs `done` itself. You keep the judging: `challenge`, `reassess`, `split` and `synthesise` are yours.

## 3. The plan changes

The plan is expected to change: any result may show that work is missing, wrong or no longer needed. To change it, edit `plan.json` in the task folder (add nodes, change or remove nodes that are not done), then run `ad plan`. A done node stays; for work that must be done again, add a new node. `ad status` shows the tree and where every follow-up stands.

## Rules

- Do the step `next` gave you, not another one. Work outside the plan is not checked and is forgotten after a context refresh: put it in the plan first.
- The task ends when `next` prints `report`, not when the last node is done.
- Never write to `state.json` or `log.jsonl`.
- On `ERROR [code]`, do what the message says.
