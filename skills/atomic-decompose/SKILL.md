---
name: atomic-decompose
description: "Carries work too large for one pass through as a plan of small checked tasks saved on disk, so nothing is skipped and the work survives a context refresh. Use when work has many parts that each need judgement, will outlast one context, or is to be planned, checked or tracked part by part; or to resume .atomic-decompose/. Not for a job that fits one pass, or one edit, fix, fact or summary."
license: MIT
metadata:
  version: 0.8.2
---
# Atomic Decompose

You split the work into small tasks and judge the results. The script keeps the plan on disk, hands out one task at a time, runs each task's check and remembers every result. `ad` is `python3 <dir>/scripts/decompose.py`, where `<dir>` is this file's folder. The script never changes your files.

If the request is one task you can do and check in one sitting, do it directly without this skill.

## Continuing a task

After a context refresh, or in a new session where `<workspace>/.atomic-decompose/` exists: run `ad status` in the workspace, then `ad next`. Do not plan again and do not redo a node that is done.

## 1. Write the plan

Read only what the plan needs. Then write a JSON file:

```json
{"question": "Does the invoice service send reminders, with tests?",
 "deliverable": "docs/reminders.md",
 "nodes": [
  {"id": "1", "title": "Reminder: the due-date rule",
   "goal": "In billing/reminder.py write due(invoice, today): true when the invoice is unpaid and 7 or more days late.",
   "files": ["billing/reminder.py", "tests/test_reminder.py"],
   "check_cmd": "python3 -m pytest tests/test_reminder.py -q --timeout=60"},
  {"id": "2", "title": "Reminder: which wording to use",
   "goal": "Read docs/tone.md and say which of its three templates fits a late invoice, and why.",
   "check": ["names one template", "gives the sentence of docs/tone.md it rests on"]},
  {"id": "3", "title": "Reminder: the email", "depends": ["1", "2"],
   "goal": "...", "check_cmd": "python3 -m pytest tests/test_email.py -q --timeout=60"}]}
```

- **`question`**: the one question the finished work answers.
- **`deliverable`**: the one file the job asks for at the end (a report, a document), where there is one. No node finishes it: nodes may put their part into it as a draft, and `report` is the step that finishes it, after the review.
- **Split so that nothing is missing and nothing overlaps.** Lay out the whole breadth of the request first: every part it names, and every part it needs but does not name. Then split each part until every node is atomic: one outcome, small enough for one sitting, with a `goal` that can be read alone (write in the facts you looked up, or name what to read).
- **A node is smaller than a deliverable.** "Implement the library" or "write the report" is a part, not a node: split it by module, class, group of functions or section. A plan with one node per deliverable gives you nothing you would not have done without it.
- **Every node has a check.** `check_cmd` is one command that fails while the work is missing or wrong, and that ends by itself: give a test run a timeout. It runs in the workspace, with a limit of 600 seconds. For research and writing, `check` is a list of points the result is judged by.
- **A check covers the node's whole goal, not only what you wrote.** Where the job comes with tests, a gate or a specification, the check runs or cites those for the node's part. Tests you write yourself must cover every behaviour the goal names: a check that passes at the first try on a few cases proves little.
- **`context`**: what every node has to know about the job and cannot guess: the tools to use, limits, where things are. Every brief carries it.
- **`depends`** lists the nodes whose results a node needs. Leave it out where there is none.
- Optional: `files` (the files the node may change), `assumes` (what the node takes for granted), `skill` (a skill the node follows).

## 2. Run it

```
ad start --root <workspace> --plan <file>
```

`start` prints the task folder and the next command. Every command prints the command to run after it; run that. The loop is:

1. `ad next` prints an action.
2. **`do`**: do what the brief says, no more. Write the response file it names, with five headings: `Result`, `Evidence`, `Not as expected`, `Needs`, `Follow up`. Be honest in the last three: write what contradicted the brief or surprised you, what you could not find out, and under `Follow up`, one per line, what the result shows is worth looking into or doing that no node covers; or `none`.
3. Run the check command yourself while you work, and call `ad done <id>` when it passes: a node has two tries at `done`. If `done` fails, read the end of the log it prints, correct the work and run it again. Never change a check so that it passes.
4. **`reassess`**: a node failed its check twice. Do not try a third time. Change the plan as the action says: split the node into smaller ones, or correct its goal.
5. **`review`**: no node is left, and that is not yet the end. Hold the whole result against the question and against what the job was given, and read what nodes reported. If anything is missing or wrong, add nodes and go on; an empty plan with time left is not a reason to stop. The review lists every follow-up (`F1`, `F2`, ...), and each has to be decided before the plan can stand. Score how much the answer needs it: 10 the request names it, 8 a check stated in the request cannot pass without it, 5 the answer is better with it, 2 pleasant to have. At the threshold the review prints or above, add a new node for it with `"from": ["F1"]` (three follow-ups a node at most); below it, run `ad park F1 --score N --why "<your reason>"`. Score honestly: a parked follow-up is work not done, and the report lists it.
6. **`report`**: the review found nothing more to do. Finish the deliverable now where the plan names one, from every result. Then answer the user's question from the results, and say plainly what was not finished and what the nodes reported.

## Sub-agents

If your harness can start sub-agents (a tool or command that runs a task in a fresh context), use them for the nodes: run `ad next --many 3` wherever this file says `ad next`. It hands out up to that many nodes that do not need each other, with the sentence to give each sub-agent. A sub-agent sees only its brief, so the plan's `context` and each `goal` must hold all it needs. It runs `done` itself. You keep the plan, the review and the report.

## 3. When the plan has to change

The plan is expected to change: a result may show that work is missing, wrong or no longer needed.

- After each `done`, ask: does this result change what is left to do? `done` and `status` show what nodes reported.
- To change the plan, edit `plan.json` in the task folder (add nodes, change or remove nodes that are not done), then run `ad plan`.
- If you looked and the plan holds, go on; `ad plan --stands` records that. At the review it is refused while a follow-up is undecided.
- A done node stays. For work that must be done again, add a new node.

## Rules

- Do the node `next` gave you, not another one. Work outside the plan is not checked and is forgotten after a context refresh: put it in the plan first.
- The task ends when `next` prints `report`, not when the last node is done. Finish the answer or the deliverable then, from all the results.
- Never write to `state.json` or `log.jsonl`.
- On `ERROR [code]`, do what the message says.
