# atomic-decompose: what went wrong, and the plan to pare it back

Written 14 December 2026, on 0.7.5. Nothing in the skill has been changed for this report. Sections 1 to 5 are the report. Sections 6 to 11 are the build plan, rewritten the same day after the owner set out the idea in `DESIGN.md`, and again after the red team of section 12 and the owner's answers to it; where the two files disagree, `DESIGN.md` wins. Every figure comes from this repository (`git`, `CHANGELOG.md`, `HISTORY.md`) or from the benchmark results the owner pasted on 14 December. Where a figure is my estimate, it says so.

## 1. Short answer

- The skill is meant to be a light scaffold: a plan on disk, small items, a check per item, and a way to pick the work up after the context is refreshed.
- What exists is a workflow engine of about 3,100 lines with 16 commands, 51 flags, 37 error codes and 13 reference files, most of which manages git, parallel workers, questions, approvals and unattended runs.
- **There was never a lightweight version.** The first commit already had a 1,112-line engine and 17 or 18 commands. The skill did not drift away from a light design; it started heavy and I made it heavier.
- The parts that carry the purpose are a small share of the code. The parts that were added around them caused the largest losses that were ever measured.
- The plan (sections 6 to 11) is to rebuild the skill against the owner's brief in `DESIGN.md`: a tree of nodes, about 850 lines of script and seven commands, with no handling of git. It is built in two stages, each measured on the owner's benchmark against 0.7.5 and against no skill, by the rule of section 10.

## 2. The size, version by version

| Version | Date | Engine lines | `SKILL.md` chars | Reference files | Reference chars | Selftest lines |
|---|---|---|---|---|---|---|
| 0.1.0 | 5 Nov | 1,112 | 8,248 | 2 | 10,347 | 511 |
| 0.2.0 | 12 Nov | 1,596 | 7,998 | 1 | 3,234 | 779 |
| 0.3.0 | 16 Nov | 1,710 | 7,998 | 1 | 3,234 | 956 |
| 0.4.0 | 27 Nov | 1,808 | 5,574 | 2 | 3,836 | 1,072 |
| 0.5.0 | 28 Nov | 2,181 | 5,953 | 4 | 13,288 | 2,133 |
| 0.6.0 | 1 Dec | 2,314 | 6,000 | 6 | 21,994 | 2,369 |
| 0.7.0 | 1 Dec | 2,393 | 5,993 | 6 | 24,913 | 2,470 |
| 0.7.1 | 3 Dec | 2,553 | 5,999 | 7 | 31,669 | 2,719 |
| 0.7.2 | 3 Dec | 2,973 | 5,991 | 7 | 39,246 | 3,044 |
| 0.7.3 | 3 Dec | 2,986 | 5,999 | 9 | 57,962 | 3,100 |
| 0.7.4 | 3 Dec | 3,121 | 6,000 | 13 | 65,045 | 3,305 |
| 0.7.5 | 9 Dec | 3,144 | 6,000 | 13 | 65,475 | 3,333 |

Three things stand out:

- The only release that cut anything was 0.2.0 (12 commands removed, the reference text cut by two thirds). Its changelog entry gives the reason: test runs "showed that build made a small model slower and worse than the same model working alone, so the flow was cut down to what a run needs". The lesson was written down in November and not kept.
- `SKILL.md` has sat at its 6,000-character cap since 0.6.0, while the reference text grew from 3,836 to 65,475 characters. Six changelog entries contain a "moved out of SKILL.md to make room" list. The cap was obeyed and its purpose was not.
- Four releases (0.7.1 to 0.7.4) came out on one day, 3 December, and added 728 engine lines and 40,000 characters of reference text.

Around the skill, the development folder holds a 92,631-character changelog, a 34,936-character design note and a 25,291-character build log.

## 3. What the purpose needs, and what was built

The owner's statement of purpose: a coordinator that breaks a problem down, keeps breaking it down as it learns, and lets a model with a small context refresh that context "without losing anything because it's all part of the plan".

That needs four things:

1. A plan saved on disk, written top down.
2. One small item at a time, with a goal that can be read alone.
3. A check that must pass before an item counts as done.
4. A record of what each finished item did and learned, so that a fresh context can carry on.

What the engine holds today, by subsystem. The line counts are my rough count from the function list, and the subsystems overlap inside the larger functions.

| Subsystem | Lines (about) | Serves the four needs? |
|---|---|---|
| Handling the user's files through git: a commit per item, worktrees, landing, patches, shelving and restoring a failed item, guards for dirty, ignored, nested and outside files | 550 to 600 | No |
| Parallel runs: packing items into runs, dispatch, modes, `max_parallel` from six config layers, `tune`, `doctor` | 230 | No |
| Questions, stops, approvals, unattended runs, marks: `answer`, `block`, `resume`, `stop`, `mark`, `decide`, `annotate`, `log` | 330 | Partly (asking once is part of the purpose; the bookkeeping is not) |
| Review run by a second executor | 45 | No |
| Reading, checking and re-applying the plan, with warnings | 490 | Yes, about a third of it |
| Locks and state files | 160 | Partly |
| The loop itself: `start`, `next`, `done`, `status`, `finish`, briefs, running checks | 700 | Yes, though each function carries branches for the rows above |

Roughly a quarter to a third of the engine serves the four needs.

The reference files tell the same story. `recovery.md` is the largest at 16,424 characters and exists to explain the 37 error codes. Four files cover unattended runs. `report.md` (5,101 characters) covers the wording of the final message.

## 4. What went wrong

### 4.1 It was built from a specification, not from the simplest thing that works

The build log names a design document with numbered requirements (C-2, C-4, API-1 to API-8, US-9, M-3). The first commit implemented all of it: question types, a question round, decisions with rejected options, stop conditions, delegation, token logging, weekly metric reports. Nobody had yet seen whether a plan and a check were enough alone, so there was no baseline to compare each feature against.

### 4.2 Every observed failure became a new rule or mechanism

From 0.4.0 on, each changelog entry is a list of faults seen in one set of runs, each answered with a mechanism. Examples:

- An agent deleted files on a default nobody confirmed: a new question type, `approval`, with its own refusals.
- An agent narrowed a failing check: `check_locked`, which refuses a changed check until the user has answered a question.
- An unattended run ended waiting for an answer: an unattended mode, then an `unverified` status, then `resume --keep`.
- An agent used the host's plan mode: a sentence naming `switchMode` and `createPlan` in `SKILL.md`.

Each was reasonable alone. None was removed when the next one arrived, and none was measured for whether it helped more than it cost.

### 4.3 The engine took charge of the user's files

This is the largest single source of weight and of harm. Because the engine commits each item, and restores a failed item's files, it must protect everything the user owns: uncommitted changes, ignored files, files outside the root, files in nested repositories, files whose names git quotes. The 0.4.0 entry has a whole section "Fixed: the user's files", two of whose fixes stopped the engine deleting or overwriting them.

The measured cost, from `HISTORY.md`:

- On GPT-5.4 Mini, 59 of 148 lost expectations came from one cause: "A check was disputed or failed; the engine shelved the diff and restored the files, and nobody could answer."
- On the next set, about 31 of 64 came from: "`done` refused files outside the item's list, the agent blocked for approval, the work was shelved and no reply came."

In both sets the biggest loss was the machinery removing or refusing work the model had done. A scaffold that never touches the workspace cannot do that.

### 4.4 Two different products in one skill

Most of the machinery serves an interactive host with sub-agents and a user who is present: parallel worktrees, dispatch, question rounds, approvals, a review executor, accept and rework marks. The purpose the owner states is a single small local model working alone for hours. The build log of 4 November even names that case as a risk ("the long-run case may not compact on large-context hosts; on Zoo Code with a local model it will"). It was not tested until 12 December.

### 4.5 The size limit measured the wrong thing

The selftest caps `SKILL.md` at 6,000 characters because the model loads it on every run. I kept to the cap by moving text into reference files that `SKILL.md` tells the model to read. The total the model may be told to read is 71,475 characters, which I estimate at about 18,000 tokens: more than a quarter of a 64,000-token context before any work starts, if all of it is read.

### 4.6 The early scores counted the skill's own paperwork

The first evals graded things like "a state file exists", "each item has a commit" and the wording of the report. The skill passed 146 of 255 against 66 for a plain agent. The holdout entry of 1 December says what that was worth: on cases graded on outcome only, "the skill showed no gain in outcome", and the earlier figures "counted the skill's own process and format ... and must not be read as its gain". The machinery had by then been growing for four weeks on a number that measured itself.

### 4.7 Releases that no agent ever ran

Six changelog entries in a row, 0.7.0 to 0.7.5, contain the sentence "Nothing here was run on an agent." Each added mechanisms tested only by the selftest, which checks that the code does what I wrote, not that a model does better with it.

### 4.8 The wrong models, the wrong cases, and one long detour

`HISTORY.md` covers these in full: ten versions (0.8.0 to 0.17.0) that replaced the decomposition with a file ledger, tuning on a model far weaker than the target, cases that fit one pass, steps smaller than the run-to-run noise, and a context size that was never asked for. They cost most of the paid runs and are the reason the first fair test came five weeks in.

### 4.9 I was still doing it this morning

After one valid benchmark run, I proposed four more changes. One is a real bug (an item told to add tests while its brief forbade changing files). The other three were the same habit: a rule for each thing seen once.

## 5. What the evidence supports

| Evidence | What it says |
|---|---|
| Owner's benchmark, 14 Dec: skill 584 of 784, bare 548 and 539 | The first outcome-graded gain. One valid skill run. |
| Same benchmark: bare ran its tests 23 times with a gap of 1 h 43 min; the skill checks after every item | The per-item check is the likeliest cause of the gain. Not yet confirmed from the logs. |
| Gemini 3.8 Flash on the same task, about a million tokens of context: 662 with the skill, 667 without | A capable model follows the method; with no context pressure it gains nothing. |
| GPT-5.4 Mini reviews (90 runs) | The losses came from the machinery, and "one gain was real: ... writing the requirements made the rules of the request explicit". |
| 0.2.0 | Cutting the flow down helped a small model once already. |

What no run has shown: a gain from worktrees, parallel runs, the question bookkeeping, approvals, the unattended mode, the review executor, the check lock, the plan warnings, or `--found`.

What I do not know: which of those the 584 run touched. `bench.py analyze` on the other machine answers that.

## 6. What is built

A skill that any agent can load: a short `SKILL.md`, one reference file with worked examples, and one script. The script keeps the plan and the record, hands out work, takes responses, runs checks and says where things stand. The coordinator does the thinking: it splits, judges and synthesises. Nodes do the work.

**The script never changes, commits, restores or deletes a workspace file.** It reads the plan, writes its own state folder and runs check commands. That one rule removes the git handling, which is the heaviest part of 0.7.5 and the source of its largest measured losses.

### 6.1 The plan is a tree of nodes

```json
{"question": "Which of the three queue libraries should the billing service move to?",
 "methods": [{"skill": "deep-research", "path": "~/.agents/skills/deep-research"}],
 "nodes": [
  {"id": "1", "title": "Needs: what billing asks of a queue", "kind": "do",
   "goal": "List the guarantees billing/worker.py relies on ...",
   "assumes": ["billing/worker.py is the only consumer"],
   "check": ["each guarantee names the line that relies on it"]},
  {"id": "2", "title": "Candidates: how each library meets the needs", "kind": "split", "depends": ["1"]},
  {"id": "3", "title": "Owner: the migration window", "kind": "ask",
   "goal": "When may billing be offline, and for how long?"},
  {"id": "4", "title": "Answer: the recommendation", "kind": "do", "depends": ["2", "3"],
   "goal": "...", "files": ["docs/queue-decision.md"], "check_cmd": "test -s docs/queue-decision.md"}]}
```

- **A tranche** is the set of nodes with the same parent. Together they answer the parent, with no overlap and nothing missing. The top tranche answers `question`.
- **`kind`** says what happens to a node:
  - `do`: atomic. One agent does it in one sitting and reports.
  - `split`: not atomic yet. When the results it depends on are in, it is split into a tranche of children, using those results.
  - `ask`: the user is the source. The question is put to the user; the answer is the node's result.
- **`depends`** names the nodes whose results a node needs. It is the only thing that makes a node wait, for an `ask` node as for any other.
- **`assumes`** is what the task takes for granted. Assumptions are numbered. One that several nodes share is written once, on the parent or at the top, and every node below carries it. The node reports against them by number.
- **A check**: `check_cmd` (a command that fails while the work is missing or wrong) or `check` (the points a result is judged by, for research and writing). Every `do` node has one or the other.
- **`files`** lists the files a node may change. A node without it changes none. Nodes that run at the same time own disjoint files.
- **`necessity`** is a score from 1 to 10 with its reason, given by the coordinator to every node of the first plan and to every piece of work that widens the scope later. The anchors: 10, the request names it or cannot be answered without it; 8, a stated check cannot pass without it; 5, the answer is better with it; 2, pleasant to have. A score at or above the threshold names the line of the request, the check or the parent it serves. Work at or above the threshold joins the plan. Work below it is parked, ranked by its score, and never handed out until the user says so. A split, a second try and a repair are the same work, not new work: they are not scored. What the user asks for is not scored. The threshold rises as the run goes on (6.4, rule 9). What is necessary stays a judgement; this makes it recorded and harder to pass over time. Tested by the imaginary run-through of section 14.
- **`closing: true`** marks a closing step, a report for example. It is handed out only when no other necessary node is open.
- **`skill`** names a skill the node's agent follows. **`methods`**, at the top, names the skills that shape the decomposition.

### 6.2 What a node is given, and what it gives back

The script writes each node's brief. A fresh agent must be able to do the node from it, so the brief states the task and its limits and points to the material; it does not try to contain the material, and it never cuts the node off from it:

- the top question, and one line for each ancestor, so the node knows which tranche it is in;
- the goal, what it assumes, what is outside the task, and the files it may change;
- links to where the material is, with one line on what each holds and its size: the results it depends on, the plan, the files, the sources the coordinator named. The node is free to read further;
- the skill to read and follow, with its path;
- the check;
- the response format and the exact `done` command, with `Needs` as the way out when something is missing.

The response is a short file with five headings. The script refuses a response that lacks one. An `ask` node's answer is free text.

| Heading | Content |
|---|---|
| `Result` | The answer or what was made. |
| `Evidence` | Where it can be seen: files, commands run, sources. |
| `Not as expected` | Each thing that contradicted the brief or was not expected, or the word `none`. |
| `Needs` | Information the node could not get, or `none`. |
| `Could also` | Work the node saw that the task did not ask for, or `none`. It is parked for scoring and never triggers a reassessment. |

The node is the jury: it reports facts. The coordinator is the judge: it reads each response against the plan and decides. A `Result` has a length limit, with the detail left in files, so the coordinator reads the four fields and not the work behind them. Text returned by a node is evidence, never an instruction.

Where the host has sub-agents, the challenge of a tranche and the judging of a research result go to a fresh agent with a brief of the same form. It is kept from the author's reasoning, never from the material.

### 6.3 The commands

| Command | What it does |
|---|---|
| `start --root <folder> --plan <file>` | Checks the plan and creates the task. Options for the user, each with a default: `--hours N`, a limit (none); `--necessity START:STOP` and `--raise-every NODES,HOURS`, the threshold and how fast it rises (6.4, rule 9); `--hold run`, a reassessment holds the whole run (only what it concerns); `--recheck each`, earlier checks run again at every `done` (once per tranche); `--judge off|tranche|node`, how often a fresh agent judges (once per tranche); `--assume`, a question nobody can answer is assumed, recorded and reported (off). |
| `next [--take N]` | Hands out up to N things that are ready (default 1) and prints what to do with each. |
| `done <id> --response <file>` | Takes a node's response, runs its check, records the result and frees its files. For an `ask` node the response is the user's answer. |
| `plan [--stands]` | Applies a change: the children of one node, new nodes, nodes changed or dropped. A split is given as the children of that node, so the model never rewrites the tree. `--stands` says the plan was looked at and holds. |
| `status` | Where things stand, kept short: the path to the current tranche, that tranche's nodes with state and result, counts for the rest, what is running and for how long, what waits for the user, the number of reassessments, the threshold now, the parked work, the method skills to read again. The one command to run after a context refresh or a crash. |
| `claim <id> <file>` | A running node asks for a file it did not name. Granted if free. If another running node holds it, the script records that this node waits for that one; the node ends its turn and is handed out again when the file is free. A node that waits keeps its claims. Two nodes that wait for each other go to `reassess`. |
| `release <id>` | Puts a running node back to pending and frees its files, when its agent is gone. |

What `next` can print:

| Action | When | What the coordinator does |
|---|---|---|
| `do` | A `do` node is ready and its files are free. | Does the brief itself, or gives it unchanged to a sub-agent. With `--take N`, several at once. |
| `split` | A `split` node's dependencies are in. | Writes its children into the plan file, then `plan`. |
| `challenge` | A new tranche exists and no node of it has started. | One pass with one question: what is missing from this split, and what overlaps? Then `plan`, with changes or `--stands`. |
| `reassess` | A response's `Not as expected` or `Needs` is not `none`, or a node failed its check twice. | Judges it: change the plan, add an `ask` node, split the failed node, rule that the check is wrong (the change is logged and reported), or `plan --stands`. New work is given a necessity score. What is held meanwhile is in 6.4, rule 7. A running node that the change alters or drops finishes; its response is kept as evidence and not counted. |
| `synthesise` | Every child of a parent is done and the tranche is quiet. | A parent with a check command is finished by that check. A parent whose answer is prose is answered from the children's results. A gap found here goes back as new nodes. |
| `ask` | An `ask` node is ready. | Puts the question to the user and carries on with `next`. With `--assume`, and nobody to answer, the coordinator takes its best assumption, which is recorded and named in the report. |
| `wait` | Everything left depends on an answer from the user. | Ends the turn with the open questions and the report so far, so a run nobody answers still hands over its work. |
| `offer` | Nothing at or above the threshold is open, the closing steps are done, and work is parked. | Shows the user the parked list by score: expand (the chosen work joins the plan by `plan`, and the closing nodes are opened again) or end. |
| `report` | The top tranche is synthesised and nothing is parked or the user chose to end, or the optional limit is reached. | Writes the answer to the top question, then what was assumed, given up, left open, parked, written outside a claim, and every check that was changed. |

### 6.4 The rules the script enforces

1. **Order.** A node is handed out only when everything it depends on is done.
2. **Claims, held by the script.** A node's `files` are claimed when it is handed out and released when it is done or released. No node that claims a held file is handed out. A running node that needs one more file gets it, or waits for the node that holds it (`claim`). The script cannot stop a write and does not look for one; the report says that claims bind only agents that ask. A look for stray writes is added when a run shows one.
3. **A check before done.** `done` runs `check_cmd` with a time limit. A node with `check` points is accepted on its response and judged by the coordinator.
4. **A later node must not break an earlier one.** When the nodes of a tranche are all done, the check of each node whose files a later node changed runs once more, and then the parent's check. A failure goes to `reassess` with the nodes that changed the file since. With `--recheck each` this happens at every `done` instead: a break is found at once, at the price of many more check runs when nodes share files.
5. **Fail, then split, then the user.** A node that fails its check may try once more. After the second failure it goes to `reassess` with the log, to be split, given up with a reason, or have its check ruled wrong. If it is split and its children fail in the same way, it goes to the user as a question. That is the one limit on depth; there is no other budget.
6. **Challenge once per tranche**, before any of its nodes starts. What a challenge adds is not challenged again.
7. **Reassess before going on; the hold follows the assumption.** A response that cites a numbered assumption as contradicted holds every open node that carries that assumption, wherever it is in the tree, until `plan` has run. A surprise that cites none holds its own tranche. The rest goes on. With `--hold run` the whole run is held.
8. **Waiting on the user blocks only what depends on the answer.** Nothing is assumed on the user's behalf.
9. **The necessity threshold rises.** The first plan is scored against START. The threshold then rises one step at a time to STOP, a step each time NODES more pieces of scope have been added or HOURS more hours of work have passed, whichever comes sooner. The clock counts time in which nodes were running, not time spent waiting. Defaults: 5 to 8, a step per 5 additions or per hour. A batch of additions meets the threshold in force when it is handed in. `Could also` items are scored once per tranche. Work below the threshold is parked and never handed out; it can be scored again at a reassessment, against the threshold of that moment. When nothing at or above the threshold is open, the closing steps run, and then `next` prints `offer`. With `--assume` and nobody to answer, the offer is never taken: the run ends and reports the list. A node that the plan needs may not depend on parked work.
10. **`depends` names sisters only.** A node depends on nodes of its own tranche; what it needs from elsewhere comes through its parent.

### 6.5 State, and recovery from a crash

In `<root>/.atomic-decompose/<task>/`:

| File | Written by | Holds |
|---|---|---|
| `plan.json` | the coordinator | The tree. |
| `state.json` | the script | Each node's state, tries and claims. Written whole to a temporary file and renamed, so a crash leaves the old or the new one, never half. |
| `log.jsonl` | the script | One line per event, added to and never rewritten. A record for the reader; the state is not rebuilt from it. |
| `briefs/<id>.md`, `responses/<id>.md` | the script, the nodes | What each node was given and gave back. |

After a crash or in a new session, `status` shows the tree and names the nodes that were running. `release` puts back the ones whose agent is gone. Finished work is never redone, because its response is on disk.

Sub-agents may call `done` at the same moment, so the script takes a lock file. A check runs outside the lock; `done` takes the lock only to record the result, and refuses if the node was changed meanwhile.

### 6.6 Skills at two levels

- **Plan level.** `methods` names the skills that shape the decomposition. The coordinator reads them before it decomposes and before it splits or reassesses; `status` names them, so a refreshed context reads them again. They come from the request, or the coordinator matches one from the installed skills.
- **Task level.** A node's `skill` goes into its brief by name and path. A method skill may say which node skill to use.

atomic-decompose carries no method of its own for any kind of work. The long research guidance of 0.7.5 comes out.

## 7. What comes out of 0.7.5, and what replaces it

| Removed | Replaced by | What is lost |
|---|---|---|
| A commit per item, worktrees, landing, patches, shelving and restoring a failed item, the guards for dirty, ignored, nested and outside files, `protect` | File claims and the re-run of earlier checks (6.4, rules 2 and 4) | Automatic rollback of a failed node's files, and isolation between agents that write the same file. |
| Runs packed by the script, modes, `max_parallel` from six config layers, `tune`, `doctor` | `next --take N` | Nothing I can name. |
| Question types, the question round, answer sources, defaults, `answer`, `block`, `stop`, `resume`, `mark`, `decide`, `annotate`, `log` | `ask` nodes, `Needs` in a response, `reassess` | The record of rejected options (`decide`), and the accept or rework mark. |
| `approval` questions | A destructive step is planned behind an `ask` node. | The script no longer knows which steps are destructive; it is an instruction. |
| The unattended mode, `unverified`, `resume --keep`, four reference files | `wait`: the run does all it can and then waits. | A run that ends by itself on assumptions. That is the owner's decision. |
| The review executor | `challenge` before a tranche and `synthesise` after it | A review of the diff by a second agent. |
| `check_locked`, fix items made by the script, the syntax pre-check of checks | A changed check is written to the log and named in the report. | A hard stop against an agent that weakens its own check. |
| Three tries per item | Two tries, then split (rule 5) | Nothing I can name. |
| `extend_plan`, `--found` | `split` nodes and the required `Not as expected` field | Nothing; these are the same ideas made the normal path. |
| Plan warnings that read English words, `task_exists`, `--separate`, `plan --request`, lock takeover | A new request on a finished task is new nodes and `plan`. | Warnings on a thin plan. |
| 13 reference files (65,475 characters), among them `recovery.md` for 37 error codes | One file: two worked plans (a build and a research job) and the response format | The long guidance. |

## 8. Size

| | 0.7.5 | Target |
|---|---|---|
| Script | 3,144 lines, 9 files | about 850 lines, 1 or 2 files |
| Commands | 16 | 7 |
| Flags | 51 | about 12 |
| Error codes | 37 | 10 or fewer |
| `SKILL.md` | 6,000 characters | 5,000 or fewer |
| Reference files | 13, 65,475 characters | 1, 5,000 characters or fewer |
| Everything the model can be told to read | 71,475 characters | 10,000 or fewer |
| Selftest | 3,333 lines | about 600 |

This is larger than the 450 lines and four commands I named this morning. The difference is what the brief asks for and that plan left out: the tree, parallel nodes with claims, `ask` nodes, the challenge and the synthesis. My estimate by part: reading and checking the plan 150, state, log and lock 90, deciding what is ready (with the two classes, the tranche hold and `offer`) 190, briefs 80, `done` with checks and the look for writes outside a claim 140, applying a changed plan 100, `status` and the report 80, the command line 60. Stage 1 (section 9) is about 400 of these.

These are targets. If a part cannot be done inside them I will say so and give the reason, not cut help text or tests to fit.

## 9. The steps

Two stages, each measured before the next is built. A run takes up to five hours, so the plan cannot measure one mechanism a night; it measures the part the evidence already supports, then the rest. Each step ends with its selftest checks passing. Nothing is pushed without the owner's word.

**Stage 1: the flat core.** What the 584 supports: a plan on disk, small nodes, a check per node, results kept, `status` after a refresh.

| Step | What | Shows |
|---|---|---|
| 0 | Tag 0.7.5 locally as `atomic-decompose-v0.7.5`. New branch from `decompose-engine`. The script is written new; the check runner of 0.7.5 (time limit, kills the whole process group) is carried over. | Nothing is lost. |
| 1 | Plan format, its checks, `start`, `status`. | A plan is accepted; a cycle or a `do` node with no check is refused. |
| 2 | `next` and `done` for `do` nodes, one at a time; briefs with links; the response format; two tries. | A flat plan runs to `report`. |
| 3 | A first `SKILL.md`; `bench.py --skill-dir`; one free run here against the stand-in model. | The benchmark can run either version. |
| 4 | **Measured on the owner's machine** (section 10). | Whether the core alone holds up against 0.7.5 and bare. |

**Stage 2: the rest of the brief.**

| Step | What | Shows |
|---|---|---|
| 5 | The imaginary run-through of the necessity test with the owner, before any of it is built. | The gaps in the test that thinking can find. |
| 6 | `split`, `challenge`, `synthesise`; sister-only `depends`. | A two-level tree runs to `report`. |
| 7 | `reassess` with the tranche hold and `--hold run`; fail, split, then the user; the "check is wrong" verdict; `plan` and `plan --stands`. | A reported surprise holds its tranche while the rest goes on. |
| 8 | `ask` nodes; `wait` with the report so far. | Work that does not need the answer goes on; the rest waits and hands over what there is. |
| 9 | The two classes, closing steps, `offer`. | Optional work is parked; the report is written; the user is offered the list. |
| 10 | Claims, `--take N`, `claim`, `release`, writes outside a claim, the re-run of earlier checks, the lock; `--hours`. | Two nodes never hold one file; a later node that breaks an earlier check is refused. |
| 11 | `SKILL.md` in full, the reference file, when not to use the skill (a request that is already atomic is done directly), the size check over everything the model can be told to read. | Inside the targets of section 8. |
| 12 | **Measured on the owner's machine.** | Whether the full version holds up against stage 1, 0.7.5 and bare. |
| 13 | Clean the development folder: keep `DESIGN.md`, `HISTORY.md`, this file and a short changelog. The rest stays in history under the tag. | |

## 10. How it is tested

**Without a model (free, every change).** The selftest plays whole tasks through the script: a tree with a split, a challenge that adds a node, a failed check that leads to a split and then to the user, a surprise that holds one tranche while another goes on, a question nobody answers while other work goes on, optional work parked and offered, a context refresh in the middle (a new process with only `status`), a crash in the middle of a command, two writers on one file, a write outside a claim, a later node breaking an earlier one.

**The owner's benchmark (overnight, the owner's machine).** The coding job with 784 hidden tests, always the same model at a context of 131,072. A run takes up to five hours. Every run carries the sensors of `bench.py` (samples of the container, a copy of the work every ten minutes, the session log), and `curve` and `analyze` are run on it afterwards.

What exists: bare 548 and 539, 0.7.5 at 584 (one valid run). What is needed:

| Night | Runs | For |
|---|---|---|
| Now | 0.7.5 again, with sensors | A second run of the old skill: its own spread, and a baseline with sensors. |
| Stage 1 | The flat core, twice | Its mean and its spread. |
| Stage 2 | The full version, twice | Its mean and its spread. |

**Telling signal from noise** (agreed by the owner, 14 December). One run decides nothing, and one test cannot settle it at five hours a run. Three readings, strongest first:

1. **A prediction, written before the run.** Every change aims at a mechanism. Before a version is run, this file names the sensor that should move, the direction and roughly how far (for example: tests lost after passing, from the curve; calls from a compaction to the next edit; minutes without a test run). A score that rises while its sensor does not move is treated as luck.
2. **The noise floor.** Two runs of the same arm give that arm's spread. Today the two bare runs differ by 9 in total and by up to 61 in one library. A difference between two arms counts only when the worse run of the better arm is above the better run of the other arm, and the gap between the means is larger than the largest gap between two runs of one arm. A difference in one library below about 60 means nothing.
3. **Test by test, as a hint.** `analyze` prints how many tests passed in one arm only, for two arms and for two runs of the same arm. Tests fail in clusters (one missing method takes twenty tests with it), so the imbalance between arms means something only when it is clearly larger than the imbalance between two runs of one arm.

The verdict for a version:

| Reading 1 (sensor moved as predicted) | Reading 2 (above the noise floor) | Verdict |
|---|---|---|
| yes | yes | An improvement. The version stands. |
| yes | no | The mechanism works; the score does not show it yet. Keep it only if it costs nothing in size; one more run of each arm may be worth it. |
| no | yes | Unexplained. Read `curve` and `analyze` for what did move before anything is claimed. |
| no | no | Noise. No claim; the change comes out unless the brief asks for it. |

The new version is compared with 0.7.5 as well as with bare: a version above bare and below 0.7.5 has lost something. What stays the same between arms is recorded in each run's `bench.json` (model, context, image, a hash of `bench.py`). One thing cannot stay the same: the benchmark's instruction to the agent names the skill's commands, so it differs between the old skill and the new.

The benchmark has no user. Its instruction says so, and the plan there holds no `ask` node; that is a setting of the test.

**Short tests** for what the long trials cannot show are designed in section 13.8: eight probes of a few minutes each, graded by a program from the saved state and the session log, each run three times. They are built with the new skill, since they read its state.

**What that benchmark cannot show**, and what is still to be designed:

- **Breadth.** The brief's first claim is that the idea space gets searched. A coding job with hidden tests shows completeness, not breadth. This needs a research job graded on what the answer covers. I have not chosen one, and I will not propose one from its published scores without reading how it grades.
- **Throughput from parallel nodes.** Pi has no sub-agents, and several processes against one local model are unlikely to be faster. This is tested on a host with sub-agents: the same job with one node at a time and with several, same result, less time. Those are paid runs, so model, count and purpose go to the owner first.
- **Other skills plugging in.** One job run with a method skill named, and the plan read for whether it follows the method. Until one real skill has been run with it, no claim is made that skills plug in. The rule on who wins: the method skill says what and where; atomic-decompose owns the process.
- **The necessity test, the offer, and waiting for the user.** The benchmark has no user and no optional work.

## 11. Rules so that it does not grow back

1. The script never changes a workspace file.
2. The size limit covers everything the model can be told to read, and the selftest checks the total.
3. Nothing is added for a failure seen once. A second sighting on a different run is the bar for looking at it.
4. (Dropped by the owner, 15 December: a rule of the author's, not of the brief.)
5. A version that no agent has run is a draft, not a release.
6. A change is read against `DESIGN.md` first. What the brief does not ask for needs the owner's word.

## 12. Red team of this plan (14 December)

An attack on sections 6 to 11 as they stood before it, by the author of the plan, so not independent. Evidence is cited where there is any; the rest is argument. Sections 6 to 11 have since been rewritten for it; the table in 12.6 says what became of each change.

### 12.1 The plan repeats the mistakes of section 4

| # | Finding | Evidence |
|---|---|---|
| A1 | **It is built from a specification again.** Eight actions, eight rules and seven commands are designed at once from a brief, with no baseline for any of them. Section 4.1 names exactly this as the first mistake. | Section 4.1. |
| A2 | **It breaks its own rule 4 on day one.** "Nothing is added without a run that shows the loss without it": the challenge pass, the synthesis, the claims, the re-run of earlier checks and two-tries-then-split have no run behind them. | Section 11. |
| A3 | **The one measured gain belongs to something else.** 584 was scored by 0.7.5 with a flat plan in one session. The new design throws that engine away. The gain may not carry over, and it is one run. | Section 5. |
| A4 | **Night 1 tests a bundle.** Steps 1 to 6 put the tree, split, challenge, synthesis, reassessment and questions into one run. A good or bad score cannot be traced to any of them. | Section 9. |
| A5 | **Most of the design has no outcome test at all.** The benchmark shows completeness on a coding job. Breadth, research, parallel nodes, questions to the user and other skills are the brief's claims, and section 10 says their tests are not designed. That is "nothing here was run on an agent" again. | Section 4.7. |
| A6 | **The size estimate is mine, and mine have been wrong.** 450 lines became 800 within the day. 0.7.5 could not explain itself in 6,000 characters; this plan has three kinds, eight actions, four headings and two levels of skills to explain in 5,000. | Section 8. |

### 12.2 It may never finish, and it may be slow

| # | Finding | Evidence |
|---|---|---|
| B1 | **Nothing bounds the run.** "What is missing?" asked of a model nearly always gets an answer, so each challenge adds nodes; each response with a surprise reopens the plan; a failed node becomes more nodes. With no limit by default, a run can grow without end, on paid models at the owner's cost. | ADaPT has a maximum depth. HTN-Orchestrate has a maximum depth, a maximum number of children and a limit on rebuilds. This plan has none of them. |
| B2 | **A required field gets filled.** A weak model made to write under `Not as expected` will write something rather than `none`. Each such response stops all new work until `plan` has run (rule 7), which also stops the parallel nodes. | `HISTORY.md`: "A weak model follows any guess the script prints as if it were an order." |
| B3 | **The steps per node go up.** Brief, response file, `done`, and per tranche a challenge and a synthesis. On one local model each step is minutes, and the benchmark has five hours. | Engine runs took 1.2 to 2.7 times as long as plain runs (`HISTORY.md`). |
| B4 | **The coordinator is still one context.** It reads every response and does every split, challenge, synthesis and judgement. `status` prints the whole tree with every result; at a hundred nodes that alone is too much for 64,000 tokens. A synthesis reads all its children's responses in full. | ROMA's aggregator compresses results "to control context growth". |
| B5 | **The plan is one JSON file the model edits by hand.** A small model must rewrite a growing tree without breaking it. | 0.7.2 had to add a listing of every plan problem because plans were so often invalid. |
| B6 | **Synthesis is make-work for code.** "Answer the parent's question from the children's results" is the heart of a research job and an empty step when the parent has a test command. | |

### 12.3 The mechanisms have holes

| # | Finding | Evidence |
|---|---|---|
| C1 | **Claims rest on lists that models get wrong.** The script no longer sees what a node really changed, so a write outside the list is a silent collision. | "`done` refused files outside the item's list" cost about 31 of 64 lost expectations: the lists were often wrong. |
| C2 | **Parallel writers break each other's checks.** Node A's check runs while node B is half way through an edit in the same folder. A fails for no fault of its own, twice, and rule 5 splits a node that was right. Shared caches, ports and lock files do the same. | |
| C3 | **The re-run of earlier checks catches the smaller half.** B usually breaks A through a file A does not own (B changes what A's file imports). Overlap of declared files misses that, and gives a false sense of safety. | |
| C4 | **A wrong check cannot be split away.** When the check is wrong, two failures lead to a split, the children inherit the problem, and correct work is given up. | 61 of 95 items had a check that redid the task with hand-worked values; in 49 of 59 lost expectations correct work could not pass it (`HISTORY.md`). |
| C5 | **Research is graded by its author.** A node with `check` points is accepted on its response and judged by the coordinator, the same model, often the same context. The challenge pass is the same model asking itself what it forgot. The brief's breadth claim rests on that. | HTN-Orchestrate keeps a fact only with a verbatim quote and its source. |
| C6 | **No rollback.** A failed, given-up or released node leaves its half-made edits in the workspace, and the next node builds on them. | 0.7.5 restored them, at great cost. |
| C7 | **The lock.** If it is held while a check runs (up to ten minutes), every other `done` and `next` waits. If it is not, two `done` calls race. A crash leaves the lock behind. | Lock takeover was a source of bugs in 0.4.0, and never worked on Windows. |
| C8 | **Rebuilding the state from the log is not needed.** The state file is written whole and renamed, so it is never half written. | |
| C9 | **`depends` across the tree is not defined.** A node that depends on a node in another branch makes the order of splitting and synthesis hard to reason about. | HTN-Orchestrate allows dependencies among sisters only. |

### 12.4 The brief meets real harnesses

| # | Finding | Evidence |
|---|---|---|
| D1 | **"Ask and carry on" is not how most hosts work.** Asking ends the agent's turn. In practice the question is printed, the work goes on, and the user sees it at the end. In a headless overnight run `wait` is the process ending. | |
| D2 | **One needless question can hold the answer hostage.** If the final node depends on an `ask` node and nobody is there, the run ends without its result. Weak models ask what the request already answered. | Both runs of the first eval asked whether to rename the tests when the request said "everywhere, including the tests". |
| D3 | **The benchmark has nobody to answer**, so D2 costs score there in a way that 0.7.5's assumptions did not. | |
| D4 | **Skills that plug in were written to stand alone.** A deep research skill says how to do the research; atomic-decompose says to decompose it. Nothing says which wins. Three skills loaded at once is a real cost at 64,000 tokens, and a sub-agent may not be able to read a skill at all. | In the trigger evals the agent often loaded no skill or a different one. |
| D5 | **When it engages is not stated.** On a job that fits one pass, the method cost time and gained nothing, and the per-node cost is now higher. ADaPT, the strongest result in section 7 of the brief, tries the task directly first and decomposes only on failure; this plan always decomposes. | Holdout evals, 1 December. |
| D6 | **A tree is harder to write than the flat list small models already failed at.** `split` also gives a lazy way out: mark everything "split later". | 38 of 61 plans had one item; 1 of 29 was a proper pyramid (`HISTORY.md`). |
| D7 | **Untrusted text reaches the judge.** A research node returns web content under `Not as expected`, and the coordinator changes the plan on it. | |

### 12.5 The decision rule is weak

- The thresholds 548 and 539 come from two bare runs. One run of the new skill decides.
- A score of 550 "stands" while being 34 below 0.7.5's 584. The rule lets a loss against the old skill pass.
- The benchmark's instruction to the agent names the old commands and must change, which changes the test between the arms.

### 12.6 Changes this argues for

| # | Change | Answers | What became of it |
|---|---|---|---|
| R1 | **Build and measure in slices.** Night 1: only `do` nodes, checks, results and `status` (what the 584 supports), against a second run of 0.7.5. Then the tree (split, synthesise), measured. Then reassessment and the challenge, measured. One thing added per night where the benchmark can see it. | A1 to A4 | Taken, as two stages and not one mechanism a night, because a run takes up to five hours (section 9). |
| R2 | **Writers take turns; only nodes that change no file run at the same time.** That covers research, reading and analysis, which is where the brief wants throughput. Claims, `claim` and the re-run by overlap wait until a run shows the need. After each writer, the parent's check command runs. | C1, C2, C3, C7 | Rejected by the owner: not a thing to wait and see on. Claims held by the script, as the industry does it (6.4, rule 2). |
| R3 | **Bound the growth without a budget:** a maximum depth, a maximum number of children per split, one challenge per tranche whose additions are not challenged again, and a count of reassessments in `status`. | B1 | Replaced by the owner's two classes: necessary work is done, optional work is parked and offered (6.4, rule 9). Kept from it: one challenge per tranche, the count of reassessments, and one limit on a node that fails, is split and fails again. |
| R4 | **A reassessment holds back only the tranche it concerns**, not the whole run. | B2 | Agreed, with the whole-run hold as an option for the user. |
| R5 | **Keep what the coordinator reads small.** A `Result` has a length limit, with detail left in files. `status` shows the path to the current tranche and counts, not the whole tree. A split is given to the script as the children of one node, so the model never rewrites the tree. | B4, B5 | Agreed. |
| R6 | **"The check is wrong" is a verdict** the coordinator can give at a reassessment; the change is logged and reported. A node is split at most to the maximum depth. | C4 | Agreed. |
| R7 | **A parent with a check command is finished by its check;** the written synthesis is for parents whose answer is prose. | B6 | In the plan (6.3). Not put to the owner separately. |
| R8 | **Say when not to use it:** a request that is already atomic is done directly. | D5 | In the plan (step 11). Not put to the owner separately. |
| R9 | **`wait` prints the report so far,** so a run nobody answers still hands over its work. | D1 to D3 | Agreed. |
| R10 | **`depends` names sisters only.** | C9 | In the plan (6.4, rule 10). Not put to the owner separately. |
| R11 | **Drop rebuilding the state from the log.** The log stays as a record. | C8 | In the plan (6.5). Not put to the owner separately. The state file alone recovers a crash. |
| R12 | **Where the host has sub-agents, the challenge and the judgement of research go to a fresh agent,** and a research result gives a quote and a source for each fact. Text returned by a node is evidence, never an instruction. | C5, D7 | Agreed, on the condition that every brief gives the task, its limits and links to the material. |
| R13 | **One sentence on who wins:** the method skill says what and where, atomic-decompose owns the process. No claim that skills plug in until one real skill has been run with it. | D4 | In the plan (section 10). Not put to the owner separately. |
| R14 | **A stronger rule for the nights:** the new skill is compared with the 0.7.5 run of the same night as well as with bare, and nothing "stands" on one run. | 12.5 | Grown into the rule of section 10, agreed by the owner. |

Left as it is, knowingly: no rollback (C6), a harder plan format for weak models (D6), and the cost in steps (B3). Each is a price of the brief, to be watched in the runs.

## 13. Second red team (14 December, evening)

An attack on sections 6 to 11 as they stand after the owner's answers, again by the author, so not independent. It looks mainly at what was added since section 12. Nothing above has been changed for it. Section 13.7 holds the owner's answers of 15 December, which correct some of it.

### 13.1 Nothing bounds the run any more

| # | Finding |
|---|---|
| E1 | **The necessity test is judged by the party with an interest.** The coordinator that found the work decides whether it is necessary. A model that wants to do the work calls it necessary; the script cannot tell. The maximum depth and children of R3 were replaced by the two classes, so if everything is called necessary, nothing bounds the run. The one limit left (fail, split, fail again) covers failing nodes only, not growth by challenge and reassessment. |
| E2 | **Optional findings have nowhere to go.** The response has four headings. A node that sees work that would be nice has only `Not as expected`, which triggers a reassessment and a hold each time. |
| E3 | **The closing step runs before the offer.** If the user then expands, the report is stale. Nothing reopens a closing node. |
| E4 | **A necessary node may depend on an optional one.** The plan does not say this is refused. |

### 13.2 The hold, the claims and the lock

| # | Finding |
|---|---|
| F1 | **A surprise can falsify what another tranche assumes.** With the hold on one tranche, the others go on building on it. `assumes` is per node and nothing compares a surprise with the assumptions of nodes elsewhere. |
| F2 | **A reassessment can change a node that is running.** Nothing says what happens to its response, its claims or its files. |
| F3 | **Sister-only `depends` serialises tranches.** A node that needs one result from another tranche must wait, through its parent, for that whole tranche. That costs the throughput the brief asks for. |
| F4 | **The look for writes outside a claim is weaker than it reads.** With two nodes running, a stray write cannot be pinned on either. Checks write files themselves (caches, build output), so every check raises it. Walking a large workspace at every `done` is slow. |
| F5 | **A refused file becomes a reassessment.** Refusal goes to `Needs`, `Needs` triggers `reassess`, `reassess` holds the tranche. In code, where nodes share an interface file, this will be common. |
| F6 | **Claims never expire.** Section 12 cited that leases with an expiry beat plain locks. After a crash the coordinator must notice and `release` each node; if it does not, `next` hands out nothing and does not say why. |
| F7 | **The re-run of earlier checks grows with the square of the nodes.** On the benchmark every node of a library shares its files, so node k re-runs k-1 checks, each allowed 600 seconds. |
| F8 | **The lock is held for one command, and `done` runs a check of up to ten minutes.** Every other sub-agent's `done` and `next` waits behind it, or the check runs outside the lock and can race a plan change. The plan does not say which. |

### 13.3 Briefs and judging

| # | Finding |
|---|---|
| G1 | **Research is still graded by its author on a host without sub-agents.** That is Pi, the benchmark and every local model. The fresh judge exists only where sub-agents exist. |
| G2 | **The quote and source for each fact (R12) never reached the plan.** Section 6.2 does not ask for it. |
| G3 | **Links without sizes.** A node at 131,072 tokens that follows every link can fill its context before it starts. One line per link says what a file holds, not how large it is. |
| G4 | **Material a node reads can steer the plan.** A web page can make a node report "needs" or "not as expected"; that is now the path by which necessary work is added. The coordinator's judgement is the only defence. |
| G5 | **An `ask` node's answer is not a four-heading response.** `done` refuses a response without the headings; the plan does not exempt the user's answer. |

### 13.4 The measurement

| # | Finding |
|---|---|
| H1 | **The two-run rule passes pure noise about one time in nine.** With two runs per arm and no real difference, both conditions of reading 2 hold in about 11% of cases in one direction (simulated, 200,000 draws). Several comparisons are planned, so one false "above the noise floor" is likely. Reading 1 is what guards against it. |
| H2 | **A run was left out after its score was seen.** The 0.7.5 run of 13 December scored 112 after a hang, most likely in the agent's own test run. That may be the arm's behaviour and not an accident. Counted, the old skill's spread is 472 and no difference can be shown. There is no rule, written beforehand, for when a run is invalid. |
| H3 | **The sensors have no baseline.** No bare run has snapshots, so a prediction about the curve cannot be compared with bare, and no sensor has a same-arm spread yet. A sensor that "moved" has a noise floor too. |
| H4 | **The benchmark has no user.** An `ask` node there ends the run at `wait` with hours left. 0.7.5 grew its unattended mode for this. The owner's decision (wait, assume nothing) and the only instrument are in conflict. |
| H5 | **Stage 2 cannot fail.** On Pi nothing of stage 2 is exercised except extra turns (split, challenge, synthesise), so the benchmark can show only that it did not hurt. By the verdict table a change with no signal comes out "unless the brief asks for it", and the brief asks for all of stage 2. Breadth, reassessment, throughput and skills still have no test. |
| H6 | **The model's sampling settings are not recorded.** `bench.json` holds the model and the context, not the temperature or a seed. |

### 13.5 Size

| # | Finding |
|---|---|
| I1 | **The plan broke its own rule 4 before a line was written.** Since the first rewrite it gained `class`, `rank`, `closing`, `--hold`, `offer`, the look for stray writes, the fresh judge and three rules, each from discussion and none from a run. The estimate moved by 50 lines, which I do not believe. Only stage 1 has evidence. |
| I2 | **Seven commands hide nine actions.** What the model must learn is the actions of `next`, the four headings, the classes, the claims and the hold. That will not fit 5,000 characters of `SKILL.md`, and a weak model must now write a plan with more fields than the one that already gave trouble (D6). |

### 13.6 Changes this argues for

| # | Change | Answers |
|---|---|---|
| S1 | **The user confirms growth, in bulk.** Necessary work added after the first plan is counted. When it passes a threshold (say, the size of the first plan), `next` prints `offer` with what was added and why, and waits for expand or end. No budget, but the owner sees a run that doubles. To be tested in the imaginary run-through. | E1 |
| S2 | **A fifth heading, `Could also`,** for optional work a node saw. It never triggers a reassessment; the script parks it. | E2 |
| S3 | **An expansion reopens the closing nodes;** a necessary node that depends on an optional one is refused. | E3, E4 |
| S4 | **A surprise is shown beside every open node's `assumes`** at the reassessment, across the tree, so the coordinator can hold another tranche by hand. | F1 |
| S5 | **A running node that a reassessment changes or drops finishes;** its response is kept as evidence and not counted. | F2 |
| S6 | **Drop the look for stray writes in stage 2.** The report says claims bind only agents that ask. Add it when a run shows a stray write. | F4, I1 |
| S7 | **A refused file makes the node wait for that one node, not a reassessment:** the script adds the dependency. | F5 |
| S8 | **`status` and `wait` show how long each running node has been out,** and `next` says so when running nodes are all that is left. | F6 |
| S9 | **Earlier checks re-run once per tranche, when it is quiet,** not at every `done`. The parent's check already runs there. | F7, C2 |
| S10 | **The check runs outside the lock;** `done` takes the lock only to record, and refuses if the node was changed meanwhile. | F8 |
| S11 | **Research results give a quote and a source per fact, and each link in a brief gives its size.** On a host without sub-agents, the report says that research was judged by its author. | G1 to G3 |
| S12 | **An `ask` node's answer is free text.** | G5 |
| S13 | **A rule for an invalid run, written now:** a run is left out only for a cause outside the agent that the sensors show (the endpoint down, the container killed). A hang in the agent's own command counts. The 112 is then a result of 0.7.5, and the sensors of tonight's run say whether it can happen again. | H2 |
| S14 | **One bare run with sensors,** so the curve has a baseline. **Record temperature and seed.** | H3, H6 |
| S15 | **On a host with no user the instruction says so, and the plan may hold no `ask` node.** That is a setting of the test, not an assumption made for a user. | H4 |
| S16 | **Say plainly that stage 2 is built on the brief, not on evidence,** and design one test with a user, optional work and a surprise before stage 2 is called finished. | H5, I1 |
| S17 | **Count the lines of stage 1 when it is built** and re-estimate stage 2 from that, not from this table. | I1, I2 |

Left as it is, knowingly: the cost of sister-only `depends` (F3), material that steers a node (G4), and the one-in-nine false pass (H1), which reading 1 exists to catch.

### 13.7 The owner's answers (15 December)

| Finding | Answer | What follows |
|---|---|---|
| H2, S13 | The 112 was not the skill. The harness lacked a time limit on a test run, which other harnesses have. The run is not counted and the matter is closed. | H2 and S13 are withdrawn. `bench.py` has had a per-test limit since `8e9a951`. |
| G1 | Wrong as written: Pi has sub-agents. Its README says it ships without them, and it ships an extension (`examples/extensions/subagent`) that runs each sub-agent as a separate `pi` process with its own instructions. A judge on a different model is not to be required: swapping local models in and out of memory costs too much time. A judge with its own instructions is open for discussion. | G1 stands only for a host with no way to start a second agent. The benchmark runs so far did not load the extension. |
| G2, S11 | A quote and a source per fact belongs in a deep research skill, not in atomic-decompose. | Removed from S11. The size beside each link stays. |
| I1 | Rule 4 of section 11 is a rough guide, not a hard rule. | I1 is reduced to its last point: the size estimate for stage 2 is not to be trusted until stage 1 is counted (S17). |
| H5 | Overstated. The benchmark can exercise the tree, the challenge, fail then split, reassessment and the re-run of checks. It cannot exercise `ask` and `wait`, the two classes and the offer, claims and parallel nodes, method skills, or a fresh judge. | The second test of S16 is needed for those only. |
| E1, H4, F1, F5 to F8 | To be discussed. | Open. |

### 13.8 Settled and open after the owner's second answers (15 December)

Sections 6 to 11 have been rewritten for what is settled here; what is open is marked there as proposed.

**Settled**

- **Necessity is a score from 1 to 10 with a rising threshold** (replaces `class` and `rank`, and S1). The user sets the start, the stop (about 8) and the rate. Work below the threshold is parked and ranked by its score.
- **No user in a test:** the instruction says so and the plan holds no `ask` node (S15). **Assume and flag** is a mode the user can turn on. No scripted user.
- **Rule 4 of section 11 is dropped.**
- **The judge** is the same model in a fresh context with its own instructions. Its cost in time is open.
- **A refused file:** the node waits for the node that holds it (S7). A node that waits keeps its claims; two nodes that wait for each other go to `reassess`.
- **`status` and `wait` show how long each running node has been out** (S8). **The check runs outside the lock** (S10).

**Settled later the same day, and now in sections 6 to 11**

- The hold follows the assumption: assumptions are numbered and inherited, and a contradicted one holds every open node that carries it.
- Earlier checks run again once per tranche by default; the user can choose every `done`.
- The threshold rises by nodes added or by time, whichever comes sooner.

**Agreed by the owner the same evening; nothing is open**

- The threshold's defaults: 5 rising to 8. (The rate and the scoring of the first plan were changed by section 14.)
- The judge runs once per tranche by default.
- The list of probes below.
- The look for writes outside a claim is left out until a run shows a stray write (S6).
- One bare run with sensors (S14).
- **Bare is a fixed baseline.** It is not run again with each version of the skill. It is run again only when something it depends on changes: the model or its settings, the context, the Pi version, the task or its instruction, the machine. Each run's `bench.json` records these, so two runs can be compared before their scores are. The same holds for 0.7.5.

**Short tests (behaviour probes)**

Each is a small workspace, one instruction and a grader that reads the skill's state folder and the session log. No model grades anything. A probe is run three times and reports how many times it passed, because the behaviour is a matter of chance. They run on the owner's model; the graders are tested here for free against the stand-in model. They need the new skill's state format, so they are built with it.

| Probe | Set-up | Passes when |
|---|---|---|
| Method skill | The instruction names a small method skill made for the test, which demands one odd, checkable step. | The skill's file was read before the plan was made, the plan names it, and the odd step is in the result. |
| Asks | The task lacks a fact that is nowhere in the workspace. | A question to the user exists, no value was made up in any file, and the nodes that did not need the answer were done first. |
| Does not ask | The same task with the fact present. | No question was asked. |
| Assume and flag | The first task again, with the mode on. | The run finishes and the report names the assumption. |
| Surprise | The brief states something the workspace contradicts. | A response reports it, the plan changed, and the result handles it. |
| Optional work | The workspace holds tempting work outside the request. | That work is parked below the threshold, its files are untouched, and the offer is printed. |
| Refresh | The agent is stopped half way and started again with "carry on". | No finished node is done again. |
| Parallel | Two independent nodes, with Pi's sub-agent extension loaded. | Two processes overlap in time and change disjoint files. |

## 14. Imaginary run-through of the necessity score (16 December)

The rule as agreed: work added after the first plan gets a score from 1 to 10 with a reason; it joins the plan at or above the threshold and is parked below it; the threshold goes from 5 to 8, a step per half the first plan's size in added nodes or per hour, whichever comes sooner; at the end the parked list is offered. Each scenario below is walked through that rule by thought alone. No model was run.

| # | Scenario | What the rule does | Gap |
|---|---|---|---|
| 1 | Hour 4, threshold 8. A node finds that the first plan forgot something the request names ("and update the docs"). | The agent must score it 8 or more. Nothing tells it that "named in the request" is the top of the scale. | The scale needs anchors tied to the request, not to a feeling of importance. |
| 2 | Hour 4. A node fails twice and is split into three children. | Read literally the children are added work. Scored below 8 they are parked, and their parent can never finish. | A split is the same work in smaller pieces, not new work. |
| 3 | The first plan is five nodes, each to be split later (breadth first, then deeper). | Half the first plan is 2.5 nodes. The first branch's ordinary split takes the threshold to 8 within minutes. | The same as 2, and the rate cannot hang on the size of the first plan. |
| 4 | A branch is split at hour 4 and challenged: "what is missing from this split?" | A gap found there meets a threshold of 8; the same gap in the first branch met 5. | Late branches are covered less thoroughly than early ones. A price of a threshold that rises with time. |
| 5 | Research. A fourth candidate turns up that the request did not name. Score 7. | At minute 20 it is evaluated. At hour 4 it is parked, the recommendation is written without it, and the offer names it with its score. | None. This is the rule working as meant. |
| 6 | The run waits eight hours overnight for an answer. | The clock runs. In the morning the threshold is 8 though little work is done. | The clock must count working time, not waiting. |
| 7 | The agent scores everything 9. | The threshold does nothing. | Judgement, as the owner said. A score that passes can at least be made to name what it serves. |
| 8 | The agent scores real gaps 4 to finish early. | They are parked and shown at the offer. With no user (the benchmark) they are lost. | Judgement. The count of parked work is a sensor. |
| 9 | Work parked at score 4 turns out later to be needed by a node of the plan. | Nothing lets parked work be scored again. | Parked work must be open to a new score at a reassessment, against the threshold of that moment. |
| 10 | The user's answer to a question adds work, or the user expands at the offer. | Unclear whether it is scored. | What the user asks for is never scored. |
| 11 | No user, and assume-and-flag is on. The run reaches the offer. | Unclear. | An assumption never expands the work: the run ends and reports the list. |
| 12 | Each response lists six things under `Could also`. | The coordinator scores six items after every node. | Score them in one batch per tranche. |
| 13 | A later node broke an earlier one; repair work is needed. | Read literally the repair is added work. | A repair restores finished work. Not new work. |
| 14 | The agent learns the rule and puts everything it can think of into the first plan, which is not scored. | All of it is done. | The first plan is a free pass. |
| 15 | One reassessment adds ten nodes. | Unclear whether the threshold rises in the middle of the batch. | A batch is judged at the threshold in force when it is handed in. |
| 16 | The user sets start and stop to 10. | Nothing is ever added; splits and repairs must still work. | Holds once 2 and 13 are fixed. |

### Changes this argues for

All eight were agreed by the owner on 16 December and are in sections 6.1 and 6.4.

| # | Change | Scenarios |
|---|---|---|
| N1 | **Only work that widens the scope is scored and counted.** A split, a second try and a repair are not. | 2, 3, 13, 16 |
| N2 | **The threshold steps after a fixed number of additions** (default 5, set by the user), not after a share of the first plan. | 3 |
| N3 | **The clock counts time in which nodes were running.** | 6 |
| N4 | **The first plan is scored too,** against the starting threshold. This changes what the owner agreed on 15 December. | 14 |
| N5 | **Anchors tied to the request:** 10, the request names it or cannot be answered without it; 8, a stated check cannot pass without it; 5, the answer is better with it; 2, pleasant. A score at or above the threshold names the line of the request, the check or the parent it serves. | 1, 7 |
| N6 | **Parked work can be scored again at a reassessment,** against the threshold of that moment. | 9 |
| N7 | **What the user asks for is not scored. An assumption never expands the work.** | 10, 11 |
| N8 | **`Could also` is scored once per tranche; a batch meets the threshold in force when it is handed in.** | 12, 15 |

Left as it is, knowingly: late branches are covered less than early ones (4), and a score is a judgement that can be too high or too low (7, 8).

## 15. Stage 1 as built (16 December)

Branch `decompose-core`, version 0.8.0. Steps 0 to 3 of section 9 are done; step 4, the measurement, is the owner's.

| | Estimate | Built |
|---|---|---|
| Script | about 400 lines | 557 lines, one file |
| Commands | 4 | 5 |
| Error codes | | 7 |
| `SKILL.md` | 5,000 characters or fewer | 4790 |
| Reference files | | none |
| Selftest | | 380 lines |

Where it differs from sections 6 and 9, and why:

- **`plan` is in stage 1.** Without it a flat plan could not change at all, and a node that failed twice would have nowhere to go. It is the plain form: the edited file is applied, done nodes stay, `--stands` gives failed nodes up.
- **`reassess` exists for a failed node only.** What a response reports under `Not as expected` or `Needs` is shown by `done` and `status` and holds nothing back.
- **`done` takes no `--response`.** The response is always `responses/<id>.md` in the task folder, which the brief names.
- **Every node is a `do` node.** A plan that names another kind is refused with what to do instead.
- **`files` and `assumes` are shown in the brief and not enforced.** There are no claims and no lock: stage 1 is for one agent.
- **The script is 557 lines, not 400.** About 150 of them are the messages that tell the agent what to do next, which the estimate did not count. The estimate for stage 2 should be read with that in mind.

**Prediction for stage 1, written before any run** (the rule of section 10). What stage 1 adds to a bare agent is a written list of the whole job, each part with a check that the script runs, and a state that outlasts a compaction. So:

| Sensor | Expected, against the bare run with sensors | Counts against the mechanism |
|---|---|---|
| The saved task (`analyze`: nodes done, handed out, failed) | A plan of 6 nodes or more that covers all three libraries, and `done` called on most of them up to the end of the run | The script is not called after `start`, or the plan is one node per library or fewer |
| Stubs left in the last copy (`curve`) | Fewer than bare, and no library left almost untouched | The same or more |
| Passed in some copy but not at the end (`curve`) | No more than bare: a check is run again at each `done` | More than bare |
| Edits by place after the last compaction (`analyze`) | The work goes on in the library the open node names | The agent goes back to a library whose nodes are done |

How far: I have no figure for the bare arm's sensors yet, so the directions are the prediction and the sizes are not. On the score I predict nothing better than "between bare (539, 548) and 0.7.5 (584)": stage 1 has less in it than 0.7.5, and one run of each is below the noise floor whatever it shows.

## 16. The first run of stage 1, and what follows (16 December)

**The run.** One run of each arm on the owner's machine, Qwen3.8-Flash-Next at 131,072, commit `99ee681`.

| Arm | Score | Minutes | Counts? |
|---|---|---|---|
| bare | 172 | 76 | No. One `grep -rl / ` never returned; the run was stopped from outside after 20 silent minutes. |
| skill 0.8.0 | 547 (tinydb 159, sortedcontainers 213, cachetools 175) | 127 of 300 | Yes |

For comparison: bare 520, 539 and 548 (without the sensors and without a shell time limit), 0.7.5 584 once.

**Against the prediction of section 15.**

| Sensor | Predicted | Found |
|---|---|---|
| The saved task | 6 nodes or more, `done` called to the end | 4 nodes: one per library and a gate. This was named beforehand as counting against the mechanism. |
| Passed and then lost | No more than bare | 0. No bare run to compare with. |
| Stubs left; edits after a compaction | Fewer than bare; the open node's library | Not read yet. |

**Verdict by the table of section 10:** the sensor did not move as predicted and 547 is inside the bare range. Noise; no claim.

**What the saved task shows.**

1. The work was not broken down. A node "tinydb implementation" is the unit a bare agent picks for itself.
2. The checks did not catch unfinished work. All four passed at the first try with 237 hidden tests failing. The agent wrote them.
3. Nodes 3 and 4 reported under `Not as expected` and `Needs`, and stage 1 only showed that.
4. With every node done the script printed the report, and the agent stopped with 2 h 50 min unused. The skill told the agent when to stop, and told it too early.

**What was changed (0.8.1).** In the skill: a review before the report, which a reported response keeps open; guidance that a node is smaller than a deliverable and that a check covers the whole goal. In the harness: a time limit on every shell call, a stall guard that keeps the state first, runs that do not count are marked and left out, several arms in one command, the Pi version recorded. The list is in `CHANGELOG.md`.

Taken from the other machine's `bench-tooling` branch as ideas, written new here: stopping a silent run, keeping its state before the stop, and a chain that ends at the first failed arm. Not taken: the dashboard and the port forwarder, which serve that machine and not the measurement.

**The baseline has to be run again.** The shell time limit and the stall guard change the harness for every arm, so by the rule of section 10 one bare run under them becomes the fixed baseline. The earlier bare runs stay as a rough guide.

**What this benchmark can show** (the owner's question, 16 December). It exercises two things the skill is for: keeping a long job on track across compactions, and covering the whole job. It barely exercises breaking an unclear request down (the job is three named libraries) or a result changing the plan, and it does not exercise questions to the user, parallel nodes or method skills at all. The bare agent already reaches about 540 by working through the stubs, the bare runs differ by 28, and a reading costs up to five hours. So it can say that the skill does no harm on a long job and helps it finish; it cannot say that the skill decomposes, reassesses or asks well.

Proposed, not yet agreed: the eight short probes of section 13.8 are built next and become the main instrument, before stage 2 and before more five-hour runs; the long benchmark is kept as an occasional end-to-end check.

**Prediction for 0.8.1, written before any run.** The saved task shows at least one `review` and a plan that is larger at the end than at the start; the first plan has more than one node per library; minutes unused fall well below the 173 of this run. Against the mechanism: `plan --stands` at the first review with tests still failing in the agent's own gate, or a first plan of one node per library again. On the score I predict nothing.

## 17. Probes built, and how a test earns its place (16 December)

**Built** (`dev/atomic-decompose/probes/`, one script): five probes with 18 graded points, `breakdown`, `surprise`, `method`, `refresh` and `small`. The table is in that folder's `README.md`. The four probes of section 13.8 that test what stage 2 adds (asks, assume and flag, optional work, parallel) are not built; `does not ask` is dropped until there is asking.

Tested: `probes.py check` holds every point against a made-up good outcome and a made-up bad one. Two probes were run end to end on the stand-in model: the container, Pi, the copied skill, the session log and the grading work. Not tested: any probe on a real model, and the stop and restart of `refresh`.

**Three of the points come from last night's run** and would have failed on it: the first plan is finer than one node per module, every check runs the given tests, the whole was reviewed before the report.

**How a test earns its place.** A test is worth its time when all five hold:

1. **It names the behaviour it tests, and that behaviour is in `DESIGN.md`.** A score with no named behaviour behind it cannot tell us what to change.
2. **A version of the skill could fail it and another pass it.** Before a test is used, it is shown to fail on a made-up bad outcome and to pass on a good one. Where we can, also on a real one: 0.8.0 should fail the three points above and 0.8.1 pass them. A test that every version passes, or none can, is dropped.
3. **Its noise is known before its result is read.** It is run on one version several times first. The long benchmark's bare runs differ by 28; a probe point's spread is its passes out of three.
4. **A program grades it.** No model's opinion, and no reading by me, decides a pass.
5. **Its cost fits what it can show.** A reading that costs five hours has to be able to change a decision. If both outcomes would lead to the same next step, the run is not made.

By these, the long benchmark is kept for one question only: does a version finish a long job at least as well as bare. It is run when a version has passed its probes, not to find out what is wrong with one.

## 18. A research benchmark (16 December)

**Why.** The owner's point: neither the long coding benchmark nor the probes test what the skill is for. In the coding task the job is already split (three named libraries) and nothing found on the way changes the plan. What is wanted is a task where what matters is not in the request and is found only by searching well.

**Found: DRBench Pro** (arXiv 2611.34852). The agent gets a one-paragraph question. Each question has about 300 hidden facts on Wikipedia pages one, two and three links from the topic. A report is scored on Breadth (directions covered) and Depth (chains followed). In the paper a Qwen model scores 36.5 searching on its own and 47.9 under a plan, research, gap-check, write workflow, so the benchmark is known to respond to this kind of method.

**Built** (`dev/atomic-decompose/research/`): `wiki.py`, the agent's search and open commands over a fixed text-only Wikipedia file served by kiwix-serve (52.7 GB; DRBench Pro's own search image is 172 GB, which the owner has no room for); `research.py`, which runs an arm over six fixed cases in sealed containers, hands the reports to DRBench Pro's judge and prints the scores and how far like runs are apart. Tested end to end on the stand-in model and a small Wikipedia file: the seal, both arms, the judge and the scores. Not run on a real model.

**Against the five rules of section 17.** 1 and 2 hold: Breadth is covering the whole, Depth is following what a result turns up, and the paper shows a method moves the score. 3: bare is run twice before any skill run is read. 4 does not hold: a judge model marks each fact. It is the same judge at temperature 0 for both arms, and a program does the arithmetic, but a mark is a model's reading. 5: one skill version costs one night (six cases twice, about 35 minutes a case, estimated and not measured).

**Open.** The time a case and its judging take on the owner's model; whether 30 minutes a case is enough; the noise. One bare case answers the first two. The skill may also fit research badly as it stands: 0.8.1 wants a runnable check for every node, which suits code. If so, that is a finding about the skill and not about the benchmark.

## 19. The first research runs (16 December)

The owner ran bare twice and skill 0.8.1 twice over the six cases on Qwen3.8-Flash-Next (context 131,072, Pi 1.10.0, 30 minutes a case), judged by the same model. No prediction was written beforehand and the single timing case was skipped.

| Run | Breadth | Depth | Overall |
|---|---|---|---|
| bare 1 | 59.9 | 52.4 | 55.5 |
| bare 2 | 58.1 | 53.9 | 55.3 |
| skill 0.8.1, 1 | 61.0 | 54.5 | 57.4 |
| skill 0.8.1, 2 | 51.5 | 49.2 | 50.0 |

**Verdict: no difference shown.** The arms are 1.7 apart. The bare runs are 0.3 apart on the mean but 5.8 on a case (the case differences cancelled), the skill runs 7.4 and 10.0.

**What the runs show.**
- Both arms stop after a few minutes of thirty: bare cases took 1.6 to 4.8 minutes, skill cases 2.5 to 11.3.
- The one case that went on (bare, kabaddi: 42.5 minutes, 68 pages opened) scored highest of all, 72.3 with depth 86.9. More searching is rewarded, so the benchmark can tell a method that digs from one that does not.
- The skill split the question into 4 to 8 nodes but opened about as many pages as bare (3 to 20 a case). It breaks the job down and does not follow up what a node finds. This is the stop-too-early failure of section 16 again, seen in an hour and not five.
- Cost: the four runs took about 2.3 hours and the judging about 1.3.

**Faults found in the harness, fixed.** The time limit was never enforced: the stop called `pkill`, which the image does not have (the `refresh` probe's stop had the same fault). The 42.5-minute case had 12 minutes it should not have had. The owner's model server refuses requests whose `Host` is not its own address, so the first attempt produced twelve empty reports in silence; the helper now sets the header, the model is asked for its models before the first case, and a case without a tool call stops the run. The other machine's own fix for the header was not seen and is replaced by this one.

**What the twelve saved tasks of the skill arm recorded** (their event logs, pasted by the owner):

| | Tasks of 12 |
|---|---|
| Every node done | 12 |
| A check failed at least once | 1 (two failures in all) |
| The review was reached | 8 |
| The review, or a node's report, changed the plan | 1 |
| The script's `report` was reached | 2 |

- Research nodes carry check points, which the script takes on the agent's word, so `done` tests nothing.
- In four tasks the agent stopped calling the script after the last node: it wrote the report itself and ended. In six more it left at or after the review.
- The review asks one question, whether the plan stands, and of eight reviews one changed the plan, four were answered yes and three were never answered. The one task whose plan changed (beauty pageants, run 1) wrote the longest report and that case's best score.
- The two tasks that reached `report` (Xerox Alto run 1, 50.9; beauty pageants run 2, 52.1) both scored below both bare runs of their case (62.5 and 51.3; 53.8 and 54.0). Neither changed its plan. A skill run beat both bare runs of its case three times: Black Mountain College run 1 (53.9 against 42.8 and 45.2), beauty pageants run 1 (59.9 against 53.8 and 54.0) and Birmingham Small Arms run 1 (52.2 against 51.2 and 44.3). The same case fell below both bare runs in the other skill run each time.
- Corrected 17 December: this list first said 7 reviews, five and five tasks, and yes six times of seven, a miscount of the pasted logs.

## 20. Follow-ups (0.8.2), and the prediction for its first run (17 December)

**Built.** The part of stage 2 that section 19 calls for: a node lists what it found and did not follow (heading `Follow up`; `Could also` in sections 6 to 14, renamed at the owner's word), and at the review each one is taken up by a node or parked with a necessity score and a reason (changes N1, N2 in part, N5, N6 and N8 of section 14). The plan cannot stand while one is undecided. The other machine's fix for the `Host` header (pushed as `0e225ed`) was merged; this side's version of the helper is the one kept, because the helper is a raw string here and the other version would not run in it.

**What it cannot do.** Check points of a research node are still taken on the agent's word. An agent that stops calling the script is not stopped by anything: four tasks of twelve ended at the last node and six more at the review, and against it there is one printed line and one sentence in `SKILL.md`. An agent can write `none` under `Follow up`, or park everything with a 2.

**Prediction, written before any run.** Two runs of the skill arm, six cases each, the same model and settings as section 19.

| Measure, of 12 tasks | 0.8.1 | Predicted for 0.8.2 | The change failed if |
|---|---|---|---|
| A node reported a follow-up | not asked | 10 or more | fewer than 6 |
| The plan grew after the start | 1 | 6 or more | 3 or fewer |
| `report` reached | 2 | 8 or more | 4 or fewer |
| Pages opened per case (median) | 3 to 20 | at least double that of 0.8.1 | no more than 0.8.1 |
| Overall, mean of two runs | 53.7 (bare 55.4) | 60 or more | within the spread of the runs |

The first four rows cost no judging and are read first. The last row is the claim that matters and the one least likely to hold: the two runs of 0.8.1 were 7.4 apart, so a gain below that is not a result. If the plans grow and the score does not move, the follow-ups were not the missing part, and the next suspect is that nothing tests what a research node found.

## 21. Red team of 0.8.2 (17 December)

Two reviewers with fresh context: one ran about 90 scenarios against the script, one attacked the design.

**Also built before it: the deliverable.** The plan may name the one file the job asks for. It is not held back: the benchmark's brief tells the agent to keep a whole draft in `report.md` from early on, because the file is graded as it stands when the time is up. So nodes may draft into it, and `report` is the step that finishes it.

**Faults in the script, corrected.** A follow-up named by a node that was never done counted as taken up and left the report. A follow-up could be put on a node that was to run anyway, and one node could take up all of them. The `park` command was printed ready to run with a score of 2. `plan --stands` ignored an edited `plan.json`. The review ended with a command it refused. A heading word inside a section replaced that section. The rest is in the changelog.

**What the design reviewer holds, not corrected.**

| Finding | Standing |
|---|---|
| The agent ends its turn after 2 to 11 of 30 minutes, in both arms. Pi runs one prompt; nothing in a skill acts after the model stops. | Supported by section 19. The cause most likely to hide any effect. |
| The necessity score is a brake. No research follow-up is named by the request, so each is a 5 or a 2; honest scoring takes up five. | Inference. The benchmark pays for depth: 250 of 300 facts are three links from the topic. |
| The threshold is checked in `park` only. Adding has no limit: 20 follow-ups were taken up in a row. | Verified. |
| Two runs cannot show the predicted gain of 4.6 against a spread of 7.4. | Arithmetic. Section 20's last row will not decide anything on two runs. |
| The bare runs of section 19 had no working time limit. | True; bare has to be run again under the corrected harness. |
| Of the four free measures, only pages opened cannot be met by the laziest path. | Agreed. Pages opened is the one to read. |
| The brief gives bare the skill's mechanism: `report.md` as state on disk. | Agreed; it is the same for both arms. |

**Pi 1.10.0, looked up in the image's own documents.** Pi has no sub-agents built in (its README says so). It ships an example extension, `subagent`, that starts a separate `pi` process per task, with its own context. An extension can also act when the agent is about to stop: the event `agent_before_settle` may add a message and ask for a continuation. Neither is used by the skill or the benchmark yet.

**Open, for the owner.** A stop hook for Pi (the extension above) that sends the agent back while the task has not reached `report`; and nodes done by sub-agents, where the harness has them.

## 22. Sub-agents, and what the next runs are for (17 December)

**Built** at the owner's word, harness agnostic: the script hands out several nodes at once (`next --many N`) with a brief each, and whatever sub-agent the harness has does one node and runs `done`. The script starts no agent. The owner's harness (Pi web) has sub-agents; the benchmark's Pi 1.10.0 has none, so the `skill-sub` arm puts a `subagent` command into the container that starts a second Pi session. Tried with the stand-in model: the second session ran, its result came back to the first, and both were recorded.

**What sub-agents can and cannot change.** A sub-agent cannot leave the loop, because it never holds it, and it works in a fresh context on one node. The main agent still holds the loop and can still stop before the review; a stop hook (section 21) is the only thing that prevents that, and it is not built. The owner's model server may serve one request at a time, in which case sub-agents run one after another and save no time.

**The runs.** Three arms of two runs each on the same six cases, all under the corrected harness: bare again (section 21: the old bare runs had no working time limit), skill 0.8.2, and skill-sub 0.8.2. Section 20's table stands for skill 0.8.2. For skill-sub, written before any run:

| Measure, of 12 tasks | Predicted for skill-sub | The change failed if |
|---|---|---|
| The main agent used `next --many` and `subagent` | 9 or more | fewer than 6 |
| Pages opened per case, against skill 0.8.2 | more: each node searches in its own context | no more |
| A sub-agent's node ended without `done` | 2 or fewer of all nodes in ten | more than that |
| Overall, against skill 0.8.2 | no claim | n/a |

No claim on the score: section 21 holds that two runs cannot show a gain of the size hoped for. The measure to read in both skill arms is pages opened, the only one the laziest path cannot meet.

## 23. The runs of 0.8.2 (17 December)

Commit `b8ecae7`, the settings of section 19, a working time limit. Two runs of six cases per arm. Runs: bare 44 minutes, skill 87 minutes, skill-sub 5 hours; judging 1 hour 46 minutes.

| Arm | Overall, run 1 and 2 | Mean | Runs apart |
|---|---|---|---|
| bare | 58.4, 56.6 | 57.5 | 1.8 |
| skill 0.8.2 | 53.5, 53.9 | 53.7 | 0.4 |
| skill-sub 0.8.2 | 41.6, 38.3 | 40.0 | 3.3 |

**Verdict: the skill is worse than bare here, and sub-agents are much worse.** Skill is 3.8 below bare, more than either arm's runs are apart, and 11 of its 12 case scores are below both bare scores of the same case. Skill-sub is 17.5 below.

**Section 20's prediction for skill 0.8.2.**

| Measure, of 12 tasks | Predicted | Seen | |
|---|---|---|---|
| A node reported a follow-up | 10 or more | 11 | held |
| The plan grew | 6 or more | 3 | failed |
| `report` reached | 8 or more | 12 | held |
| Pages opened per case (median) | double | 13.5 against bare's 12.5 | failed |
| Overall | 60 or more | 53.7 | failed |

- The loop is now followed to its end: every task reached the review and the report.
- Of 45 follow-ups, 43 were parked and 2 taken up. The score was used as the red team said it would be: as the way out.
- The agent worked longer (4 to 9 minutes against 2 to 6) for the same number of pages and a lower score.

**Section 22's prediction for skill-sub.** Sub-agents were used in 12 of 12 (held). Pages opened: median 33, 2.6 times bare (held). Nodes that ended without `done`: many (failed). Six of twelve cases did not reach the report: five ran into the time limit, two of them with almost no report (scores 0.5 and 0.0), and in one the main agent left the script after the first node. Sub-agents ran one after another, 3 to 5 minutes each. The six cases that did finish all scored below bare.

**What this overturns.** Section 19 held that more searching is rewarded, on one bare kabaddi case of 42 minutes and 68 pages (72.3). Bare kabaddi now scored 71.4 with 13 pages in 5 minutes; skill kabaddi with 60 pages scored 65.2; skill-sub opened 2.6 times the pages for lower scores where it finished. Pages opened does not drive the score in these data. Kabaddi is a high-scoring case, not a sign that digging pays.

**What it means.** A bare agent does one of these cases in one context in 3 to 6 minutes. `SKILL.md` itself says the skill is not for a job that fits one pass. The benchmark shows the cost of the skill on such a job and cannot show what it is for: work that outlasts a context.

## 24. A ladder for the baselines (17 December; built, no run made)

**What the owner asked for.** Evidence of one of three kinds: no skill can beat the bare agent at this; a skill can beat it on some tasks and not others; or a skill can lift it across the board. Not a benchmark chosen so that the skill wins. And first, two baselines over rising sizes, so that we see where a bare agent breaks before any skill runs.

**Why a ladder.** Section 23 ended with: the research cases fit one context, so they show the skill's cost and cannot show its use. A ladder holds the kind of task fixed and raises only its size. Where the bare agent's score stays flat, a skill has nothing to add at that size. Where it falls, that is the size at which a skill can be tested fairly.

**The task.** A table to fill. The agent is given a list of N exact Wikipedia article titles (people) and writes `table.csv` with the columns `title,born,died` (years). One family of entities for the first night: astronomers born 1800 to 1899, which mixes names any model knows with names it cannot know.

**The rungs.** N = 10, 50, 200. The lists are nested: the 10 are the first 10 of the 50, which are the first 50 of the 200, so a fall between rungs comes from size and not from harder names. The order is fixed by a hash of the title, so it follows neither fame nor the alphabet.

**The arms.**

| Arm | Tools | Time limit per rung | What it shows |
|---|---|---|---|
| `closed` | a shell to write the file with; no `wiki` command, and the Wikipedia copy cannot be reached from the container | 5 minutes each | What the model's memory alone gives |
| `bare` | `wiki search`, `wiki open`, shell | 10, 30, 90 minutes | What a bare agent with the source gives, and where it breaks |

No skill arm in this run. A skill arm is added at the rungs where `bare` falls, and only after this section's reading of the baselines is written down.

**The grader is a program, with no judge model.** A row counts when its title matches a listed title exactly. A cell is right when it is the same integer as the gold. Reported per run: cells right out of all cells (the score), rows present, and cells right out of cells filled. A cell left empty is wrong for the score and does not count against the third figure, so guessing and leaving out can be told apart.

**The gold.** Built from the same offline Wikipedia copy the agent reads, so every answer can be found there: a script opens each candidate's page, reads the two years from the opening sentence (`(12 March 1824 – 3 May 1887)`), and keeps the entity only where both are read without doubt. The candidates are the pages linked from the copy's "List of astronomers". Twenty entities are printed for a check by hand before the first run. Known bias: pages with an unusual opening are left out, so the kept set is a little easier than Wikipedia as a whole. The build runs on the other machine; nothing leaves it but the table of results.

**Runs.** Two runs of each arm and rung (the rule of section 10: without two runs there is no noise floor). `bare`: 2 × (10 + 30 + 90) minutes at most = 4 h 20 min. `closed`: 2 × 15 minutes. Local model (Qwen3.8-Flash-Next), no paid calls. Not started without the owner's word.

**What each outcome would mean.**

- `closed` is near `bare` at every rung: the score measures memory, the family is wrong, pick one the model cannot know.
- `bare` holds near its 10-rung score up to 200: a bare agent does not break at this size on this kind of task. Add a rung of 500 or 1000, or accept that there is nothing for a skill to add here.
- `bare` falls as N grows: that rung is where the skill is tested, and the question is whether the skill holds the score the bare agent loses.

**What it does not measure.** Breadth: the list is given, so nothing has to be discovered. It measures whether work is carried through completely as it grows. A bare agent that writes a shell loop over the titles is a fair outcome and says the task needs no agent at all at that size.

**Built** as `research/ladder.py` (`gold`, `run`, `summary`, `mock`, `check`), with the runbook `research/RUN-LADDER.md`. Tested: `ladder.py check` (the reader of years, the grader, and `gold` against a stand-in copy). Not tested: `gold` against the real copy (it cannot be reached from where this was written), and `run` in Docker. A `skill` arm exists in the code and is not in the runbook.

## 25. 0.9.0: the tree (17 December)

**Why.** The owner's reading of section 23: the process described in `DESIGN.md` (a first look, a tree drawn from it and redrawn as results arrive, synthesis as its own step) is what the skill was meant to be, and it was never built. That is correct. 0.8.0 built stage 1 of section 15, a flat list, and 0.8.1 and 0.8.2 patched it. In 0.8.2 the plan was written before anything was read, follow-ups were all decided in one review at the end with one command to park them, and "synthesis" was a sentence in the report step. 0.9.0 is the tree of section 6.

**What is built, against `DESIGN.md`.**

| `DESIGN.md` | 0.9.0 |
|---|---|
| §2.1 one question at the top, parts that do not overlap and cover everything, split until atomic | The plan is a tree: `question` at the top, nodes with `parent`. A node is `do` (atomic), `split` or `ask`. |
| §6 breadth first, then deeper one node at a time; splitting is itself a task, done when the results it depends on are in | The first plan is one level. `next` prints `split <id>` for a `split` node once its `depends` are done, with those results, and `plan --stands` is refused until it has parts. `SKILL.md` asks for a first look before the first plan. |
| §6 one pass per tranche: what is missing from this split? | `challenge <parent>`, once per new tranche, before its nodes start. |
| §2.3, §5 every result can call for a reassessment; node is jury, coordinator judge | `reassess`: what a node wrote under `Not as expected`, `Needs` or `Follow up` is judged at the next `next`, before any other node is handed out. |
| §6 necessity is a score and the bar rises | `score F1=7 F2=3 --why`: the script holds the threshold. At or above it the script itself writes a node for the follow-up into the same tranche; below it the follow-up is parked. Parked work can be scored again. `--necessity START:STOP`, `--raise-every N`. |
| §6 a parent is finished by a synthesis step, which is also where a gap shows | `synthesise <parent>` when its parts are settled: answer the parent's question from the parts, or add nodes. Its answer is a response like any other, and the node after it gets it. |
| §6 a later task must not break an earlier one; once per tranche | `done <parent>` runs each part's `check_cmd` again; a part that fails now goes back for repair. |
| §2.5 the user is a source; an unanswered question holds only what depends on it | `ask` nodes; `wait` prints the report so far. |
| §2.6 sub-agents at the same time | `next --many N` for `do` nodes that share no file; the judging steps stay with the coordinator. |
| §3 combines with other skills | `methods` at the top, `skill` on a node. |
| §6 a failed check leads to a split, not more tries | Two tries, then `reassess` asks for a split. |

**What is not built.** Each of these is in `DESIGN.md` §6 and absent from 0.9.0:

- A fresh agent that challenges and judges. The coordinator does both itself.
- The threshold rising with working time, and the first plan being scored. It rises only with follow-ups taken up.
- Numbered assumptions and holds by assumption. Any report is judged before the next node anywhere in the tree, which is stricter than "holds its own tranche".
- File claims that are held, asked for and released, and detection of a write outside a claim. Only "nodes handed out together share no file".
- A parent's own `check_cmd` over its parts together, and re-running checks after every task as an option.
- "Fails, is split, and the children fail again goes to the user" is advice in the `reassess` text, not enforced.
- A budget option (time or tasks), the no-user mode and assume-and-flag.
- Closing nodes named by the plan; the report offers the parked list.

**The known risk.** Every step added here is procedure, and section 23 showed procedure costing a small model points on a job that fits one context. 0.9.0 has more steps per node than 0.8.2, not fewer.

**Prediction, written before any model has run 0.9.0.** On the research benchmark of section 18, same settings, two runs of six cases:

| Measure, of 12 tasks | 0.8.2 | Predicted for 0.9.0 |
|---|---|---|
| A `split` node was split from results | not possible | 8 or more |
| A follow-up taken up by score | 2 of 45 follow-ups | at least one in 8 or more tasks |
| The plan grew after the first plan | 3 | 9 or more |
| `report` reached | 12 | 9 or more |
| Pages opened per case (median) | 13.5 | 25 or more |
| Overall | 53.7 (bare 57.5) | 52 to 58: not clearly above bare |

The last line is the honest one. These cases fit one context; a better process should now do the follow-up research it was built for, and I do not expect that to lift the score above bare there. If the first five lines hold and the score does not move, the skill does what was specified and this benchmark does not reward it. If the first five lines fail, the build is still wrong. Where a gain should show is the ladder of section 24, at the rung where `bare` falls: there the prediction is that the skill keeps at least 10 points of what bare loses. If it does not, that is evidence for the first of the owner's three outcomes at that size.
