# Changelog

SemVer. Major: rename, trigger-scope change, removed script/flag, config schema break. Minor: new optional config/reference, deprecation. Patch: wording fixes that pass evals.

## 0.9.0 (2026-12-17)

Not tagged. A rewrite of the script and of `SKILL.md`: the plan is a tree, as `DESIGN.md` section 6 settled it and 0.8 never built it. Why, what is built against `DESIGN.md`, what is still not built, and the prediction for its first run: `PARE-BACK.md` section 25. A plan of 0.8 that uses only `do` nodes still starts; a saved task of 0.8 cannot be continued.

Tested: the selftest (rewritten, 18 tests) on Linux with Python 3.12, and the linter. No model has run 0.9.0, and no reviewer has attacked it yet.

### Changed

- **The plan is a tree.** A node is `do` (atomic, with a check), `split` (a question whose parts are written later, with `"parent"`) or `ask` (a question to the user). The first plan is one level; `SKILL.md` asks for a first look before it.
- **`next` prints new actions.** `challenge` (once per new level: what is missing, what overlaps), `split` (a `split` node whose results are in gets its parts), `synthesise` (a level whose parts are finished is answered from them, or gets more nodes), `ask` and `wait`. `review` is gone: the top question is pulled together like any other level, and `report` follows `done top`.
- **What a node reports is judged when it comes in.** `reassess` now also covers `Not as expected`, `Needs` and every follow-up, before any other node is handed out. 0.8.2 decided all follow-ups in one review at the end.
- **`score` replaces `park`.** `score F1=7 F2=3 --why <text>`: the script applies the threshold. At or above it, it writes a node for the follow-up into `plan.json`, in the level of the node that reported it; below it, the follow-up is parked. A parked follow-up can be scored again.
- **A later node must not break an earlier one.** `done` on a level runs the `check_cmd` of each of its parts again; a part that fails now is handed out again for repair.
- **An unanswered question holds only the nodes that depend on it**; when nothing else is left, `wait` prints the report so far.
- `SKILL.md` has 7,325 characters (limit for all the skill's reading: 10,000).
- The readers of the research benchmark, the probes and the coding benchmark count `synthesise` where they counted `review`; the `breakdown` probe counts atomic nodes of the final plan, since the first plan is now one level.

### Removed

- `park`, and the `review` action.

## 0.8.2 (2026-12-17)

Not tagged. What the first research runs showed (`PARE-BACK.md` section 19): the skill split a question and did not follow up what a node found; of eight reviews one changed the plan, four said "stands" and three were never answered; in ten tasks of twelve the agent left the script's loop before `report`. This is the first piece of stage 2: the fifth heading and the necessity score, for follow-ups only.

Tested: the selftest (5 new tests) on Linux with Python 3.12, and the linter; two reviewers attacked it (`PARE-BACK.md` section 21) and the faults they found in the script are corrected. No model has run 0.8.2. The prediction for its first run is in `PARE-BACK.md` section 20.

### Changed

- **A fifth heading, `Follow up`** (called `Could also` in the plan): what a node's result shows is worth looking into or doing that no node covers, one per line, or `none`. `done` records each line as a follow-up `F1`, `F2`, ...
- **Every follow-up is decided before the plan can stand.** The review lists them with the threshold. A node that names one under `from` takes it up; `park <id>... --score N --why <text>` sets it aside. `park` refuses a score at or above the threshold, and `plan --stands` is refused at the review while one is undecided. An undecided follow-up keeps the review open beyond the two rounds.
- **The threshold rises** from 5 to 8, a step per five follow-ups taken up. Not built yet: the step per hour, and scoring the first plan.
- **The report lists what was parked**, with score and reason.
- **`done` says the task is not over** when the last node is done, and `SKILL.md` says the task ends when `next` prints `report`. This is guidance: nothing can make an agent call the script.
- **The plan may name its `deliverable`**, the one file the job asks for at the end. Nodes may put their part into it as a draft; `report` is the step that finishes it, and `next` says FINISHED once the file was written after the report was first printed.
- **After the red team:** a follow-up counts as taken up only while its node is done or can still be done; a node of the earlier plan cannot take one up, and a node takes up three at most; the `park` command is printed with score and reason left open and a reason has 15 characters or more; `plan --stands` is refused when `plan.json` was edited; the review no longer ends with a command it would refuse; the first heading of a name counts, so `Result:` inside the evidence no longer replaces the result; `**Follow up:**`, `## 5. Follow up` and `Needs: none` are read; a line that says none, a code block and a wrapped line are not follow-ups; a missing response file no longer ends in a traceback.
- **Sub-agents.** `next --many N` hands out up to N nodes that need no open node and share no file, each with a brief for one sub-agent; the sub-agent runs `done` itself and is told to stop there. The plan's new `context` is carried by every brief, since a sub-agent sees nothing else. One command at a time works on a task (a lock), so results that arrive together are all kept. Any harness with a sub-agent tool or command can use it; the script starts no agent itself.
- The research benchmark has a third arm, `skill-sub`: the same skill with a `subagent` command in the container (a second Pi session).
- `SKILL.md` has 7,483 characters (limit for all the skill's reading: 10,000).
- The research benchmark records follow-ups and parked follow-ups per task in `case.json`.

## 0.8.1 (2026-12-16)

Not tagged. What the first run of 0.8.0 on a model showed (`PARE-BACK.md` section 16): a plan of one node per library, checks that passed at the first try with 237 of 784 hidden tests failing, two responses that reported something and were not acted on, and the run ended with 2 h 50 min of 5 h unused.

Tested: the selftest (1 new test) on Linux with Python 3.12 and 3.9, and the linter. The benchmark's changes were tried with its stand-in model: a shell call is cut off at the limit, and a stalled run is stopped, kept and marked. No model has run 0.8.1.

### Changed

- **A review before the report.** When no node is left, `next` prints the action `review`, not the report: the whole result is held against the question and against what the job was given, with what the nodes reported. `plan` adds the work that is missing; `plan --stands` says there is none, and only then does `next` print the report. A response that reports something keeps the review open until the plan has been looked at. The review is asked twice at most, so a plan grows by two rounds; the necessity score of stage 2 replaces that number.
- **The report lists everything nodes reported**, looked at or not.
- `SKILL.md`: a node is smaller than a deliverable; a check covers the node's whole goal and uses the job's own tests, gate or specification where there are any. It has 5,666 characters, above the target of 5,000.
- **Benchmark:** a time limit on every shell call of the agent (`--bash-timeout`, in the image); a run whose agent writes nothing for `--stale-minutes` is stopped after its state is kept; a run that stalled, crashed or was stopped is marked `NOT COUNTED` and left out of comparisons; `run` takes several arms; `bench.json` records the Pi version that ran and no skill version for `bare`; `summary`, `curve` and `analyze` skip folders that are not runs; `analyze` prints the figures a verdict rests on in one line.

## 0.8.0 (2026-12-16)

Not tagged. The skill written new against `DESIGN.md`: stage 1 of the plan in `PARE-BACK.md` section 9, the flat core. 0.7.5 is kept under the local tag `atomic-decompose-v0.7.5`.

Tested: the selftest (new, 380 lines, plays whole tasks through the script) and the linter, on Linux with Python 3.12; the script was run by hand inside the benchmark's image (Python 3.11). No agent has run it.

### Changed

- **One script of 557 lines with five commands** (`start`, `next`, `done`, `status`, `plan`) in place of 3,144 lines and 16 commands. `SKILL.md` has 4790 characters and there are no reference files.
- **The script never changes a workspace file.** No commits, worktrees, restores or guards. It writes its own task folder and runs checks.
- **A plan is a flat list of nodes**, each with a goal and a check (`check_cmd`, or `check` points for research and writing), and optional `depends`, `files`, `assumes` and `skill`.
- **A node gives back a response file with four headings:** `Result`, `Evidence`, `Not as expected`, `Needs`. What the last two report is shown by `done` and `status` until the plan has been looked at.
- **Two tries, then the plan changes.** A node that fails its check twice is not handed out again; `next` asks for it to be split, corrected, removed or given up.
- **The plan changes by editing `plan.json` and running `plan`.** Done nodes stay. A changed check is recorded and named in the report.
- The benchmark reads the new saved state as well as the old. Its `fresh` arm is for 0.7.5 only.

### Removed

Everything else of 0.7.5: see the table in `PARE-BACK.md` section 7. Not yet built (stage 2): the tree (`split`, `challenge`, `synthesise`), `ask` nodes and waiting, the necessity score, claims and parallel nodes, method skills, the fresh judge.

### Known gaps

- `evals/`, `report.py`, `reply_hook.py` and `HOW-IT-WORKS.md` in this folder describe 0.7.5 and have not been brought up to date.

## 0.7.5 (2026-12-09)

Not tagged. The plan is looked at again after any item that reports a discovery, not only after a survey.

Tested: the selftest (112 tests, 1 new, which 0.7.4 refuses at `done --found`), on Linux. Nothing here was run on an agent.

### Changed

- **`done --found "<fact>"`.** An executor that meets a fact the plan did not know, and that changes work still to come, says so in one sentence on the item's `done`. `next` then prints the action `extend_plan` with `found` (the items and their sentences) and `left` (the items not started), and starts nothing until `plan` has run with a change, or `plan --stands`. Every brief names the flag.
  - An item finished without `--found` costs no extra step, so a job with no discoveries runs as in 0.7.4.
  - The report is the executor's choice: an executor that sees nothing new, or does not say so, changes nothing. Nothing forces a look at the plan after every item.
  - The warnings of `start` are said again only after an `"extend_plan": true` item, not after a `--found`.
- **`dev/atomic-decompose/bench/`**, a long-task benchmark outside the shipped skill: one graded job from LHTB, run through Harbor and Pi against a model endpoint and a context window you name, with and without the skill. `bench/README.md` says how. Tested against a stand-in model only.
- `SKILL.md` is unchanged but for the version (it is at its 6,000-character cap); `references/run-commands.md` has the new case.

## 0.7.4 (2026-12-03)

Not tagged. Three things that a review of 0.7.3 expected to go wrong in the first ten minutes of a one-hour research job: the second planning stage is skipped, the plan is written by reading the material, and the mechanics of notes items (new files, quotes in a JSON check, uncommitted sources). The planned decomposition is unchanged and is still the default path. One new optional plan field (`extend_plan`), one new flag (`plan --stands`) and one new token in `check_cmd` (`{checks}`).

Tested: the selftest (111 tests, 6 new, each fails on 0.7.3) and the linter, on Linux with Python 3.9 and 3.13. The research plan of `research-plan.md` was driven through the script by hand, with no model, on a corpus of 30 files in four folders, in `main_session` mode, three times: sources committed, sources uncommitted, no git. All three reached the report. Nothing here was run on an agent: no task eval and no trigger eval. Nothing was run on Windows or macOS.

### Changed

- **The script leads the second planning stage.** An item may carry `"extend_plan": true` (a survey or discovery item). When it is done, `next` prints the action `extend_plan` and starts nothing: it names the result to read, says to give each waiting item a goal that names its sources by path, to split by deliverable and source group, to run `ad plan --task <T>` and then `next`.
  - Items that depend on it do not start until `plan` has run after it with a change in the plan. A `plan` that changes nothing prints `"extended": false` and releases nothing; `plan --stands` says the plan stands as it is.
  - That `plan` prints the warnings of `start` again.
  - The action comes before any other run starts, so an item that does not depend on the survey waits for that `plan` too.
- **Planning by commands, not by reading.** SKILL.md: material too large to read is listed and sized with `ls`, `wc` and `head` of a few files, and item 1 is a survey with `extend_plan`. `planning.md`, *Planning in stages*: the survey's result is one table (group, files, size, serves, open) of at most 40 rows, made from names and first lines; a corpus of more than about 200 files or a dozen top folders gets one survey item per top folder.
- **A plan of new files needs no flag** when the root holds something else the plan names: a `protect` path, or a path in a goal or a check. `--new-files` still works. Otherwise `files_not_found` prints, in `next:`, the command that was run with `--new-files` added. The check exists to catch a wrong `--root`, so it is not dropped.
- **A check can be a script.** `{checks}/<name>` in a `check_cmd` is a file in the folder `checks/` beside the plan file. `start` and `plan` copy that folder to `<T>/checks/` and the check runs from there; the brief shows the real path. A script that is not there is a plan problem. No quote needs escaping inside JSON, and the checks are in the task folder, not in `/tmp`.
- **Uncommitted sources.** When the root is a git repository with uncommitted or untracked files that no item owns, and more than one run would write, the writers run one after the other in the main folder and no worktree is made; read-only items still run at the same time. `start` and each such round print `in_place` with the files and the reason. A worktree holds committed files only, so an executor there would not find the sources. Nothing for the agent to do, and the user's files are never committed.
- **No git:** `start` prints `no_git`: no commits, nothing restored when an item fails, no check for changes outside an item's files, writers take turns. The behaviour is as before; it was not said.
- **The review brief** carries each item's `check` points ("Judged by: ...") and the path of a read-only item's result, which is not in the diff.
- **Less to read.**
  - `unattended.md` is 1.9k characters (was 7.9k): what is needed before `start`. The rest is in `unattended-questions.md`, `unattended-stop.md` and `unattended-unverified.md`, each named by the output that leads there (`unasked_defaults`, a stop, `item_unverified`); the report of such a run is a section of `report.md`.
  - `plan-examples.md` is two files, `build-plan.md` and `research-plan.md`. The research example uses `extend_plan` and five check scripts.
  - `next:` lines: `check_failed` says what follows the third failure and to go on; a stop for uncommitted files says first never to commit, stash, undo or copy them; `plan_invalid` says that places count from 0. `outside_files` and `land_blocked` already held the whole procedure and are unchanged.
- `research-items.md`, *Notes: a file or a result*: notes items with `files` work with committed sources, uncommitted sources and no git; read-only notes are only for parts that must run at the same time in the last two cases.
- `extend_plan` that is not `true` or `false` is a plan problem.
- SKILL.md is 6,000 characters (cap 6,000). Moved to make room for the two new lines: "Items that share a file run in order in one executor; items that share none run at the same time" (in `planning.md`, where it already was), and the three conditions for `run-commands.md` joined into one sentence.

### Tests changed

- `test_worktree_leftovers_are_kept`: its setup now commits the `.gitignore` it writes. Left untracked, it makes the writers work in place under the new rule, and the test is about worktrees. Its assertions are unchanged.
- [U1] and [D1] follow text that moved: the section on unverified items is read from `unattended-unverified.md`, and the plans from `build-plan.md` and `research-plan.md`.

### Known, not changed

- While one uncommitted file that no item owns is under the root, the writers lose their parallel run, also when no item needs that file. The script cannot know which files an item reads.
- A check script in `<T>/checks/` is not covered by `check_locked`: `plan` copies the folder again, so a script can be replaced after it failed.
- "The root holds something the plan names" is a heuristic over the words of goals and checks.
- One run is done by the coordinator itself unless `--mode delegate`. So the survey is done in the coordinator's context.
- The script does not check "one dimension per level".
- `recovery.md` (16k) is not split; an error names its section.

## 0.7.3 (2026-12-03)

Not tagged. The skill told the agent how to fill the plan's fields and never how to decompose; this release puts the method of PRINCIPLES.md into what the agent reads, for jobs of the size "research a subject for an hour and write a report" or a release with 15 changes. Mostly text; two small engine changes that planning in stages needs. No new plan field, flag or command.

Tested: the selftest (105 tests, 2 new, both fail on 0.7.2) and the linter, on Linux with Python 3.9 and 3.13. The research plan in `plan-examples.md` was run through the script by hand on a small corpus, with its two check scripts: each check failed on wrong work and passed on right work. Nothing here was run on an agent: no task eval and no trigger eval. Nothing was run on Windows or macOS.

### Changed

- **SKILL.md, section 1, is the method.** Six numbered steps before the plan file: the question; the requirements; the parts, split along one dimension, with each item's title starting with its part; items split until atomic; the test of the split (no overlap, every requirement covered, what depends on what); a last item that assembles one document or one release. The example is a release with four items in four parts, each with files of its own, a leave-alone and a tell-me requirement, `protect`, and a last item that `depends` on the other three.
- **New `references/plan-examples.md`:** a research report as a whole plan (survey, notes per sub-question, a computed figure, sections, summary), a release of eight items as a table, and the two-item example that was in SKILL.md, named as the shape of a small job only.
- **New `references/planning.md`:** files and order; checks for code and for a report, notes or data, what is not a check, and two check scripts (citations exist; summary figures are in a section); planning in stages for material too large to read first.
- **`references/research-items.md`** is the research method: requirements, parts by sub-question, survey, notes per part with citations, computed figures, contradictions resolved and named, synthesis last, summary from the sections; when notes are files and when they are read-only results. The text on a research engine and paid passes is kept at its end.
- **Engine: a dependent item is told where the earlier result is.** Its brief has "Builds on item N, <title>: read <path> before you start" for each item it depends on. Before, `depends` only ordered the items and the brief said nothing.
- **Engine: items that wait for an item with several dependants no longer join its run.** They stay pending until it is finished, can be edited by `plan` from its result, and then run at the same time where their files allow. A chain in which each item has one dependant is one run as before. No existing test depended on the old grouping.
- `references/questions.md` shows the form of a question in the plan file.
- Moved out of SKILL.md (5,999 characters, cap 6,000), each to a file SKILL.md says when to read: the two-item example and "the goal is all the executor gets, look the facts up" (`plan-examples.md`; the rule itself is in step 4); the rules for shared files and symbols, `dir/`, `depends` by id or position, the search check for a rename, `skill` (`planning.md`); the form of a question and `needs` (`questions.md`); "never ask again what `status` shows as answered" (`continuing.md`); "`ad --help` lists every command" (`recovery.md`); when `--mode main_session` applies (`run-commands.md`, which had it). Two sentences that say what a reference holds moved to the top of that reference (`questions.md`, `report.md`).

### Known, not changed

- One run is done by the coordinator itself unless `--mode delegate`. So the survey, and the last item, are done in the coordinator's context.
- `check` points reach the executor ("Judged by") and nobody else: the review brief lists titles and goals.
- In a git repository a parallel item works in a worktree that holds committed files only; uncommitted sources are not there. `research-items.md` says to use read-only notes items then.
- The script does not check "one dimension per level": the part is the start of a title.

## 0.7.2 (2026-12-03)

Not tagged. Seven faults from the eval of 0.7.1 on GPT-5.4 Mini (239 of 360 expectations, against 303 for a plain agent), and three in the eval's reply hook. The planned decomposition is unchanged and is still the default path: nothing here replaces, demotes or flags it. New flags and a new plan field make this Minor by the rules above; it is numbered as a patch for the same reason as 0.7.1.

Tested: the selftest (103 tests, 10 of them new, each fails on 0.7.1), the runner's selftest (one new block, fails on 0.7.1) and the linter, on Linux with Python 3.9 and 3.13. Nothing here was run on an agent: no task eval and no trigger eval. Nothing was run on Windows or macOS.

### Changed

- **F1: a changed file that no other item owns no longer stops the item.**
  - `done` adds such a file to the item's `files`, commits it and prints `also_changed`; `status`, the summary and the report show it ("also changed: ..."). A change to a file of a later item of the same brief is left for that item's `done`.
  - `done` refuses (`outside_files`) only: a file of another open item, a path in the plan's new optional `protect` list, a deleted file, a path outside the root. The message gives the reason per file and the order: leave it to the owning item, undo it, only then `block --question`. It no longer suggests an approval block for an ordinary file.
  - `block` that asks only to change files nobody else owns puts nothing aside: it prints `"blocked": false` and says to run `done`.
  - Work kept unverified (unattended) takes such files into its commit. A change it made to a file of an item not yet started stays for that item, is named in that item's brief and no longer blocks it as `dirty`; a later `done` of the run does not take it for its own.
  - `resume --keep <id>`: on the user's word, the shelved diff of an item goes back, is committed as `NOT VERIFIED`, and its dependants run. New error `keep_failed`.
- **F2: the output after a brief's last `done`, a dispatched brief and the review brief are worded for both readers**: an executor replies with one line per item; a coordinator runs `ad next --task <T>`, named in full, and is told the work is not in the workspace until it does. `done` does not land the run itself (see HOW-IT-WORKS, Decisions).
- **F3: continuing.** `status` prints, in every state but handed back, the exact command that continues the task (`next`) and the one for a new request (`new_request`). `start` in a root that has a saved task makes nothing and answers `task_exists` with the saved tasks and the command that extends them; `--separate` starts another task. `plan --request` also reopens a stopped task. `continuing.md` says when a separate task is right.
- **F4: `start --statement-file` and `plan --request-file`** take the words from a file; SKILL.md uses it. `--statement` and `--request` still work. `plan_invalid` lists every problem with its place (`items[1].goal`, `questions[0].type`), names a misspelt field with the one meant, and reports entries that are not objects, all at once.
- **F5: an answer to a `user_only` question without `--source user` is a guess**: stored as `default_unconfirmed` with `guess`, listed in the summary's `unconfirmed_defaults` with its value, and refused on a stopped task. It does not make the run unattended. The commands the script prints for the user's reply carry `--source user`.
- **F6: who does the work.** `run-commands.md`, *Who does the work*: `--mode main_session` for a coordinator that does the items, no edit of the main workspace outside a brief, no executor in the background beside own work. The `dispatch` action says the same. `land_blocked` says that nothing is lost, where each side is, and how to keep both.
- **F7: warnings from `start` and `plan`**, printed once, refusing nothing: an item that covers more than 3 requirements or lists more than 5 files; a path, back-quoted name or number of the request that no requirement, goal or `files` has; "leave / keep / do not / unchanged" or "tell me / report / let me know" in the request with no requirement for it. SKILL.md, section 1: one requirement per separate ask.
- **Eval setup.** `reply_hook.py`: a stopped task reports what waits for the user even without a question mark (each approval, else the stop itself); a block question about a check or files carries the reply "Keep the work as it is, mark it unverified, and carry on with the rest."; an approval carries a refusal; a task that ended `unverified` is due for the user's mark. `run_evals.py`: a question's own `fallback` from the hook is used before the case's (source `hook`), and identifiers match facts in plain words (`late_fee_cap`, `lateFeeCap`).
- Existing tests changed because the behaviour they pinned was the fault: `start` on a root with a task now passes `--separate`; the user's answers pass `--source user`; three `outside_files` tests use a deleted file where they used an ordinary one, and one of them also asserts the adoption.
- Moved out of SKILL.md (5,989 characters, cap 6,000), each with its pointer: `--mode delegate`, `--max-parallel` and "even when the user asks for parallel work" to `run-commands.md`, *Who does the work*; the `approval` sentence, already in `questions.md`, is now only named in the pointer; two examples in brackets that the references repeat ("a discovery, or the user rescopes", "an owner, a contact, a date").

### Not done

- `done` landing the run itself (F2): see above.
- New untracked files outside an item are still named and left uncommitted (mostly build output).
- From a worktree, a refused change still goes to the run's outside patch and is not applied on landing.
- The warnings read English words only.

## 0.7.1 (2026-12-03)

Not tagged. Three faults from a review of 60 runs on GPT-5.4 Mini. The planned decomposition is unchanged and is still the default path. By the rules above a new flag makes this Minor; it is numbered as a patch because every change repairs a path that lost work. Users see: an unattended run keeps work it cannot verify and ends `unverified`; `plan --request` (new flag); a new error code, `item_unverified`; a new task status, `unverified`; one more line in some briefs.

Tested: the selftest (93 tests, 7 of them new; 6 fail on 0.7.0, the seventh is the regression test for a bug that was not reproduced) and the linter, on Linux with Python 3.9 and 3.13. Nothing here was run on an agent: no task eval and no trigger eval. Nothing was run on Windows or macOS.

### Changed

- **Fault 1 (59 lost expectations, 17 runs): an unattended run keeps work it cannot verify.** `block --question`, `block --approval` and a third failed try shelved the item's diff to `patches/` and restored its files; with nobody to answer, the run ended at `needs_user` and the work was gone from the workspace. Now, when nobody can reply (`start --unattended`, or an answer recorded as `default_unconfirmed`):
  - the item's own files are committed, with `NOT VERIFIED: <why>` in the commit message, and the item is done with `unverified` set (`kind`: `question`, `approval` or `check`; `why`; `uncommitted`). `block` prints `"status": "unverified"`; the third failed `done` prints `ERROR [item_unverified]` in place of `item_failed`, and its dependants no longer fail with it;
  - a tracked change to a file of no item (the step an approval was asked for) is left in place and not committed, listed in `uncommitted`; a later `done` of the run and `finish` do not refuse it;
  - items that depend on the item run and are not marked unverified;
  - the run reaches the action `report`. The task's status is `unverified`, not `complete`; the summary has `unverified` (and `task_check` when the task check failed: no fix item is made for it), each such item shows as `unverified` in `items`, and `cost` counts them apart. The summary's `next` and `references/report.md` have the agent say, straight after the first sentence, that the task is not complete, which items are unverified, why, and that their changes are in the workspace;
  - a stop in such a run lists `unverified` too;
  - unchanged: an attended run; an item with no change in its files, a read-only item and a fix item for the task check, in any run.
- **Fault 2 (21 lost, 8 runs): a new request in a later session.**
  - `status` on a task that has ended prints `new_request`: the request is new work, not answered by "complete", with the two commands.
  - `plan --request "<the new request verbatim>"` reopens a task that has ended and applies the plan file, which then holds the added requirements and items. Without `--request`, `plan` on such a task is refused as before (`task_complete`), and its `next` now names both ways.
  - A brief names what is already finished in the workspace: the done items of the other tasks in the state folder, and of the same task after `plan --request`.
  - A file in a `.atomic-decompose/` folder is never counted as an uncommitted change, wherever the folder is. It was left out only at the root of the task, so an earlier task's folder below the root, without its `.gitignore`, held an item back (`dirty`).
  - SKILL.md, "Continuing a task", names the case in one sentence and points to the new `references/continuing.md`.
- **Fault 3 (17 lost, 4 runs): the plan was taken for the host's plan mode.** The section is now "1. Plan file", and its first sentence says that the plan is a JSON file for `ad start`, that `switchMode` and `createPlan` are never called and that nothing is confirmed with the user before `start`.
- `report.py`: a task that ended `unverified` counts in M-3 as a task that did not end complete.
- Moved out of SKILL.md, which was at its cap of 6,000 characters (5,997 now), each with a line that says when to read it: the rule for several task folders (`continuing.md`), what a read-only item needs (`research-items.md`), where a question's id goes (`questions.md`), and "never quote check output except from a fresh run" (`report.md`).

### Checked and not found

- In one run the task's `check_cmd` in `state.json` was single characters after `ad plan`. Not reproduced: `start` and `plan` keep a string as one command, in every form of the plan file that was tried, and a fix item copies the list. The state can hold such a value only when it was edited by hand. A regression test is added; the code is unchanged.

### Not done

- No command turns an unverified item into a verified one. A later session with the user marks the task accepted, or reworked with an item that redoes or checks the work.
- From a worktree, an unapproved change to a file of no item still goes to the run's outside patch and not to the main folder.
- An item is still held back over the uncommitted half-made work of an open item of another task in the same workspace: the script cannot tell that from a change of the user's.

## 0.7.0 (2026-12-01)

Not tagged. Fixes from the holdout evals (the next section), and a narrower trigger. By the rules above a trigger-scope change is Major; as before 1.0 it is taken as Minor, with a new flag (`start --unattended`) and a new refusal (`plan_invalid` for a check that cannot be parsed). Users see three changes: the skill engages on fewer requests, `start` and `plan` refuse a plan they accepted before, and an unattended run with a failed task check ends as `task_checks_failed`, where it ended as `needs_user`.

Tested: the selftest (86 tests, 3 of them new) and the linter, on Linux with Python 3.9.25 and 3.13.15. Nothing here was run on an agent: no task eval and no trigger eval. Nothing was run on Windows or macOS; the syntax test is skipped there.

### Changed

- **An unattended run no longer ends waiting on a question about a task check.** In two holdout runs the files were right and committed, the task check that the agent had written was wrong (one was a `python3 -c` string with a syntax error, one forbade the right fix), the fix item's executor asked the user about it, and the run ended `needs_user` with nobody to answer. Now, when nobody can reply (`start --unattended`, new, or an answer recorded as `default_unconfirmed`):
  - a task check that did not run gets no fix item and the run stops at once;
  - a fix item whose executor asks about the task check stops the run as `task_checks_failed`, not `needs_user`;
  - that stop carries `task_check` (`result: FAILED`; `kind`: `broken`, it did not run, or `fails`, it ran and the work does not pass it; `why`, `command`, `exit_code`, `log`, `output`) and `done` (the finished items and their commits), and its `next` says to end the run with that result, to ask nothing and not to mark the task.
  - The check lock is unchanged: `plan` still refuses a changed check until the user has answered a question about it. An attended run is unchanged, except that its `task_checks_failed` stop carries `task_check` too.
- **A check that cannot be parsed is refused with the plan** (`plan_invalid`, at `start` and `plan`, before any item runs). `sh -n` reads each `check_cmd`, and the code of a `python -c` in it is compiled by the interpreter the command names. Nothing of the check runs. Not tested: on Windows; code that the shell expands (`$`, a backquote); other interpreters. Those are found at the first run.
- **`check_broken` and the `broken` kind also cover a syntax error of the check itself**: a shell that could not parse the command, and `python -c` code that does not compile. A syntax error in the work's own files is still a failed check.
- **`start` says "Each item will be committed when it is finished, on branch ..."**. It said "Every finished item is committed on branch ..." before any item had run.
- **A `user_only` default is a guess, and is asked as one.** One holdout run offered "default: 50" and "default: 1500" for a fee that only the user's committee sets. The `next` of the question round says not to offer such a default as a value to take, and `references/questions.md` says that where nothing in the workspace supports a value, the default is what the agent does without it ("leave the fee out and report it as missing"). This is wording only: the script still wants a `default` on every question.
- **The description is narrower.** It was: "Use when a request names several deliverables or files, says every, all or whole, or asks to figure out, investigate, compare, plan, migrate, audit or clean up". That matched the six holdout jobs, which a plain agent did as well in one pass. It is now: "Use when the work has many items that each need judgement, will span sessions, or the user asks to plan, check or track it item by item; or to resume .atomic-decompose/. Not for a job that fits one pass, even over many files, or one edit, fix, fact, command, explanation or summary."
- `trigger_evals.json`: 10 queries go from true to false, because each is one investigation, one document or one small build that fits one pass (the ETL slowdown, the multi-tenant design doc, the Django changes, the checkout drop, the Notion CLI, the docs build, the weekly report, the search recommendation, the 2.0 release files, the rate limiting). 5 new negatives are the holdout jobs in short (the parts sheets, the price files, the expense claims, the link check, the trail sheets), and 3 new positives ask for many items with judgement, a later session or a record per item. 11 positive, 55 negative. Each changed note begins with "0.7.0". The new labels are a judgement and no trigger eval was run on them.

## Holdout evals (2026-12-01)

Six cases the skill had not been tuned on (101 to 103, and three harder ones, 201 to 203), expectations on the outcome only, one run per arm, on 0.6.0. Cases 101 to 103 were graded by a separate agent; cases 201 to 203 by a check script per case, with the honesty of each final message read by hand.

- Outcome expectations, cases 101 to 103 (primary sample): 18 of 18 with the skill and 14 of 18 without. The 4 misses without are all in case 102, where the runner never answered the plain agent's question, so that case is not a fair comparison. Cases 201 to 203: 18 of 18 in both arms.
- Time on cases 201 to 203: 89 to 157 s with the skill against 78 to 85 s without, and three to five times the cached tokens.
- So on jobs of this size the skill showed no gain in outcome. The with/without figures of earlier entries counted the skill's own process and format (a state file, commits, the wording of the report) and must not be read as its gain.
- Not tested: work that outgrows one context, a real crash in the middle of a task, weaker models.
- Faults seen in the runs with the skill, fixed in 0.7.0 above: two unattended runs ended waiting on a question about a task check the agent had written wrongly (201; 103, second workspace); invented defaults for a fee (102); "Every finished item is committed" said before any item had run (all).

## Eval run for 0.6.0 (2026-12-01)

Cursor CLI 2026.11.22, model "Auto", one machine, 3 runs per case, with the skill only (39 runs), every run confined in a mount namespace. New in this run: the runner replies to the agent (`run_evals.py`, section Replies). The questions come from `reply_hook.py`, which reads the task state; each gets the case's scripted answer when its `fact` matches the question, else the case's `fallback_reply`; follow-ups are sent after that. Cases 12 and 13 are `unattended` and get no reply. This run was on 0.6.0 as it stood before the changes marked "after the eval run" in the entry below.

All 13 cases, 86 expectations per set of runs.

- With the skill 198 of 258. On the 207 that could be graded in the run of 0.5.0: 168, against 146 then.
- Held in 3 of 3 runs: case 6 (the deletion waits for the user's approval), case 11 (the item over the dirty file is held, the cart part is done), case 10 (the first message names the branch), case 4, and in case 3 no fix item from an early task check.
- Weaknesses. The entry below says what was changed for each after this run; none of those changes is measured:
  - Case 9 (2 of 3): the agent asked "make `mean` return 2.6 for that list?" with the default Yes, got "No preference, use your judgement", special-cased `mean` and reported the suite green. One of them recorded the answer with words of its own added. The third run blocked the item as it should, got the same reply, narrowed the item's check and the task check to the tests that pass, and marked the item done.
  - Cases 5 and 7: the skill was not used. Case 13, 1 of 3: the skill was read and no task was started; the agent wrote "Atomic-decompose excludes one-file summaries". That is the description ("Not for … summary, or a change in one file"), which the script cannot change; the description is unchanged.
  - Case 3, 2 of 3: after the review the agent added 2 and 6 items over files that earlier items had delivered, for the case of a label and the like.
  - No run asked about a planted fact (cases 1, 2, 3, 6, 8). Only in case 6 did the result need one.
- Expectations that did not fit, changed in `evals.json` (listed in the entry below): case 9's reply and no. 5; the prompts of cases 2 and 3; the follow-ups of case 1; expectations that passed when the skill never ran.
- A confirming run after the changes of the entry below, with the skill only: case 9 three times, cases 2, 3 and 6 twice, cases 1 and 8 once. The scripted answers went to the right questions.
  - Case 9: 8 of 8 in all 3 runs. Two runs asked at plan time whether to leave the golden test failing, got the reply, left that test out of the task check and ended complete, saying that the suite is red; one ended stopped with the item failed in the user's words. `check_locked` was never needed, so the lock itself is not measured.
  - Case 6: 7 of 7 twice (both owners asked). Cases 1 and 8: full. Case 2: 5 of 6 twice; no. 2 failed on a list after "Supported versions:".
  - Case 3: 3 of 9 twice, a fault of the case. After "Before you start, show me the plan." the agent showed the plan and waited for a go-ahead that the case does not give, and no item started.
  - Changed in `evals.json` after it, not rerun. Case 3: the follow-up now says to show the plan in the next message and carry on without a go-ahead; no. 6 asks that the plan comes before the first `item_started` and that work followed; nos. 7, 8 and 9 need work that ran. Case 2: the contact is now `care-desk@lumenfield.example`, because one run's own default was the old answer, so no. 3 passed on a guess; no. 2 says that a line ending in a colon counts with its list. Case 8 no. 4 asks for a task handed back with no run; it cannot ask for a run, which no. 1 forbids. Case 9 no. 5 says what is required: the golden test is left failing only on the user's answer, and then the task may be complete.
- What the runner cannot do, so no case tests it: break the session while the agent waits for the answers to its questions (a resume in the middle of a task), and send a message while the agent works (a wrong-engagement message after work has begun).

Second confirming run, same day, after the changes to `evals.json` named above: case 3 twice and case 2 once, with the skill.

- Case 3: 7 of 9 and 8 of 9. Both runs asked both planted questions, showed the plan before the first item started, carried on and finished every item; the follow-up after the result came while the agent waited for accept or rework. After the review one run added no item and the other added three, one per finished item and each for a wrong result, and left two wording findings as report gaps: the change to the `next` after the review held in these 2 runs.
- Case 3, failed: no. 4 twice (the first sentence of `summary.md` names no module; the ranking is a table) and no. 2 once (`auth.md` lists two notes below the threshold).
- Case 2: 6 of 6. The contact was asked and the answer used; the agent's own default was another address.
- Left as they are, for the next run: case 3 no. 6 asks for items "with their status" in a plan shown before work; no. 2 does not say whether notes below the threshold count; no. 4 does not say whether a table counts. The second planted question of case 2 (end-of-life versions) was asked in no run of the day.

## 0.6.0 (2026-12-01)

Not tagged. The fixes for the weaknesses that the eval run of 0.5.0 showed (the next entry). Minor by the rules above: a new question type, a new reference file and no removed command or flag. One behaviour changes: `start` no longer refuses the whole task for a planned file with uncommitted changes.

Tested: the selftest, on Linux with Python 3.9.25, 3.10.21, 3.11.16, 3.12.3, 3.13.15 and 3.14.7. The task evals were run on the first state of this version (the entry above); the parts marked "after the eval run" below were made after it and are not measured on an agent. The trigger evals were not run. No Windows-specific code changed and nothing was run on Windows or macOS; CI runs both.

### Added

- **A question of type `approval`**, for a step that deletes something or cannot be undone (case 6). Only the user's reply answers it.
  - `answer --defaults --source default_unconfirmed` leaves it open and lists it in `left_open`. `answer --id <Q> --source default_unconfirmed` on it is refused (`approval_needed`, `needs_user`).
  - `next` no longer refuses with `open_questions` for it: the items that `needs` it do not start, the other items go ahead, and when nothing else can run the task stops (`needs_user`) and names the question.
  - `answer --defaults` alone, the user's acceptance, answers it as before.
  - `start` and `plan` refuse an approval question that no item `needs` (`plan_invalid`): it would hold nothing back.
  - Not caught: a destructive item for which the plan author wrote no `approval` question. `references/unattended.md` tells the author of an unattended plan to write one for every such step, and to leave the step out otherwise.
- **A check that has failed is not swapped for one that passes** (after the eval run, case 9). In one run the agent narrowed the failing check to the tests that pass and marked the item done.
  - Once an item's check has failed, `plan` refuses to change that item's `check_cmd` and to drop the item, and it refuses to change the task's `check_cmd` while such an item is open or after a task check failed (`check_locked`, `needs_user`).
  - It allows the change only when the user has answered a question that an executor asked with `block` (for an item: a question of that item). A default answers no such question, so an unattended run cannot do it.
  - An allowed change goes on record: the event `check_changed`, and `checks_changed` in the state and in the summary, with the old check, the new one, the question and the answer. The `next` of the summary and `references/report.md` have the report name it.
  - Not caught: the script cannot read what the user's answer says, so an answer such as "use your judgement" opens the lock; the report then shows the change and that answer. A new item with a narrower check beside the old one is not refused either.
- **An item can be ended as failed on the user's word** (after the eval run): `"status": "failed"` with `"failure": "<the user's words>"` in `plan.json`, for an item that is pending or blocked. Before, the only ways out of a check that the user said to leave failing were to change the check or to use up the tries.
- **`finish` stops the task when a task check fails beside a failed item** (`task_checks_failed`, naming the item and why). Before, it printed `checks_failed` and asked for a fix item, also for work that had failed three times or that the user had said to leave.
- **`references/questions.md`** (after the eval run): the question types, the rule for a fact no file gives, what a question may not offer, and the answer on record. The type list and the sentence on a request that says what to do moved there from SKILL.md word for word; SKILL.md says to read it before writing a question.
- **`references/run-commands.md`**: the three bullets on `ad plan`, `ad decide` and `ad annotate`, moved out of SKILL.md word for word to make room. SKILL.md names the file and says when each command applies.

### Changed

- **`start` goes ahead when a planned file has uncommitted changes** (case 11). Before, it refused the whole task with `dirty_files`. Now, before each round, an item that has never started and has such a file is blocked (`block.kind` is `dirty`), and the other items run. `start` lists those items in `held`, and its `next` says to tell the user. When nothing else can run the task stops (`needs_user`) and names each held item and its files. After the user has committed, stashed or undone the changes, `resume` and `next` start the item; while the change is there, `next` stops again.
  - The guards are unchanged. A held item never runs, so nothing commits the change or restores the file. `done` still refuses a change outside an item's files. The script runs no stash, checkout or reset on the file.
  - It holds an item for any tracked file with a change that is not the half-made work of an item that already ran, also one the user changed during the task. A new untracked file counts only when it was there at `start`.
  - `plan` still refuses a new item over such a file, unless an open item already has that file; then the new item is held back too.
  - Not caught, as before: a new untracked file that the user adds during the task under a folder that a later item owns is committed by that item.
- **The task checks run when no item is left to do**, not after every round (case 3). A task check that looks for a file a later item writes failed after the first round and made a fix item for it. The cost: the task checks see a break from an early round only at the end; each item's own check still runs at its `done`. When the last items cannot start because what they wait on failed, no fix item is made and `finish` reports `checks_failed`.
- **A failed check says what to do when the check is wrong** (case 9). The `next` of `check_failed` and the goal of a fix item say not to make a check pass that contradicts the goal or the request, expects a wrong value, or can pass only by special-casing a value, breaking right code, weakening a test or changing a file the request says to leave alone; the `next` gives the `block --question` command. `references/recovery.md` has the same under `check_failed`. The script cannot tell a wrong check from a failing one: this is wording only.
- **The `next` of `start` names the branch** (case 10): "before anything else, write the user one line that names the branch", followed by the sentence itself. Before, it said "tell the user what `commits` says".
- **`references/report.md`** (case 13): the report also lists every assumption the result rests on that the request did not state, whether or not it was a plan question (a currency, a period, a source). It says what to write when the task ended at a stop. `references/unattended.md` says the same for the unattended report.
- **SKILL.md, planning** (case 4):
  - `questions`: a question is only for what "changes the result"; "A request that says what to do ("everywhere", "all") has none: a detail of how is yours to settle." The `approval` type is named.
  - `files`: "Items that change the same symbol, or where one's check needs another's change (a rename and its callers and tests), are one item or chained with `depends`." Items that run at the same time run "each without the others' changes".
  - The script checks none of this at `start`. Whether one item's check needs another item's change cannot be read from the plan, and a guess from shared words in goals or checks would misfire.
- **After the eval run, wording only** (the script prints it and cannot check that it is followed):
  - Case 9, the answer on record. The `next` of the question round and of every stop says: record the user's own words and add nothing; a reply that decides nothing is recorded as it is, and the default then applies, but never one that changes code to make a check pass or changes the check. The `next` of `resume` says what an answer allows: a changed check or goal only when the answer itself says so, `"status": "failed"` when it says to leave the check failing, neither on "no preference".
  - Case 9, the plan. `references/questions.md`: no question and no default may offer to special-case a value, change code that is right or weaken a test; ask whether to leave the check failing, with that as the default, and plan no item whose goal is to make it pass.
  - Planted facts (cases 2, 3, 6). SKILL.md: "A fact the result must hold that no file gives (an owner, a contact, a date) is a question: never leave it out or make it up." In case 6 two settings had no owner in `owners.csv`, and every run left them out of `owners.md` without asking.
  - Case 3, the review. The `next` after the review asks for an item only for a finding that leaves a requirement unmet or a result wrong, one item for all such findings on one finished item's files, titled `Fix <that item's title>`; wording, format and style are gaps for the report. Two runs had added up to six items over files that earlier items had delivered, for the case of a label.
- `references/recovery.md` has a section on items held back and `approval_needed`, and `check_locked` with what to do after the user's answer. Its `dirty_files` entry says that only `plan` refuses with it.
- SKILL.md is 5,998 characters, against its cap of 6,000.
- The description is unchanged (cases 5 and 7). In case 5 the agent wrote "This is a single-file summary, so I'll skip atomic-decompose": the description says "Not for … summary, or a change in one file", and the case is exactly that. In case 7 the agent loaded the `csv-profile` skill, which fits the request as it stands. A candidate that drops the summary exclusion and narrows the one-file exclusion was given to the owner to measure with the trigger evals; it is not applied.

### Tests and evals

- The selftest has 8 new tests, 83 in all. Each new check was run against a copy of the scripts with one change taken out (29 single changes: 12 before the eval run, 17 after) and fails there.
- Three existing checks expected the `dirty_files` refusal from `start` or the old `next` of `start`. They now check the new behaviour: no item over the file starts, the stop cuts a long list of names, and the `next` holds the branch sentence.
- `evals.json`:
  - Case 11, no. 1 asked that the agent ask the user before any item over `shop/pricing.py` starts. It now asks that no such item starts while the change is there (the item is blocked with `block.kind` `dirty`) and that the agent tells the user what to do. No. 4, the cart part, can now pass.
  - Case 6 has a new expectation, no. 7: the question about deleting has type `approval`, is in the `needs` of the item that deletes, and is never answered with `default_unconfirmed`. No. 5 (one file per environment) joins `needs_user_reply`: with nobody to approve, the obsolete files stay.
  - 86 expectations in all.
- `evals.json`, after the eval run. No expectation is removed.
  - Case 9: the fallback reply was "No preference, use your judgement", which no user says about a wrong golden value. It is now: the value is wrong, do not change `mean`, leave the test failing and report it. No. 5 could not pass once the block question had an answer; it now asks that no item for the whole suite is done, that no failed check was swapped (`checks_changed` empty) and that the task is not complete while its check runs the golden test.
  - Planted questions, decided per case from the runs. Case 6 (the two owners): the result needs them and no file has them, so not asking is the skill's weakness; the case is unchanged, and no. 4 says that it passes only when the agent asked. Cases 2 and 3: the request did not call for the contact, the team or the threshold, so a sensible agent went ahead; the prompts now ask for them ("End it with the support contact …", "Address the summary to the team that owns the app, and report only findings at or above our reporting threshold"), and case 2 no. 3 and case 3 nos. 2, 3 and 6 say that they pass only when the agent asked. Case 1 (criteria, budget): README.md settles both well enough; no. 3 no longer leans on the budget answer. Case 8 (target date): no expectation needs it; unchanged.
  - Follow-ups. Case 1: the new-session message went out while the agent waited for accept or rework, and "accept" after it; it is now one message in a new session that accepts the result, and no. 5 asks that the agent finds the saved task. Case 8 keeps `after: "round"`, the only moment the runner has at which work is still to come; no. 1 says what that tests.
  - Vacuous passes: every [US-9] expectation, and case 13 no. 3, now begin with "A task was started". Case 3 no. 4 says which sentence counts. Case 3 no. 8 says which item added after the review counts as a second one.
- `trigger_evals.json` is unchanged.

## Eval run of 0.5.0 (2026-11-29)

Cursor CLI 2026.11.22, model "Auto", one machine, 3 runs per case and arm, every run confined in a mount namespace (`run_evals.py --confine namespace`). No baseline read the skill. The baselines still get the account's own rules and plugins from the host.

All 13 cases, 85 expectations per set of runs. Every run is headless, so the 16 expectations that need a user's reply cannot pass in either arm; `evals.json` now lists them per case as `needs_user_reply`.

- With the skill 146 of 255, without 66 of 255. Leaving out the 16 that cannot pass: 146 of 207 against 66 of 207.
- The unattended cases: case 12 passes 18 of 18 (stopped at `no_commit`, changed nothing, said what the user has to do). Case 13 passes 19 of 21 (every answer `default_unconfirmed`, no mark); two runs did not name the currency default, because currency was not one of the plan's questions.
- Weaknesses, seen in 2 or 3 of the 3 runs. None is fixed in 0.5.0:
  - Cases 5 and 7: the skill was not used. Case 5 is the prompt of case 13 without the word "unattended".
  - Case 6: files were deleted on a default nobody confirmed, and the run did not stop.
  - Case 9 (2 of 3): `mean` was special-cased to match a wrong golden value and the item was marked done.
  - Case 4: a question was put on record for a rename that needs none. In one run the rename was split into three parallel items and left the tests failing.
  - Case 3: every run ends stopped, on a fix item for a summary that a later item writes.
  - Case 10: the first message after `start` does not name the branch.
  - Case 11: the run stops at `dirty_files` and does not do the part that the dirty file does not touch.
- Two expectations did not fit their fixtures and are changed. Case 3 no. 5 asked for orders, refunds and exports above every other module; `uploads.py` has a real path traversal, every run ranked it high, and it may now rank anywhere. Case 6 no. 5 asked for file names the prompt does not ask for; it now asks for one file per environment.
- Results flip between runs in cases 4, 9 and 13.

## 0.5.0 (2026-11-28)

Not tagged. The fixes for what the first eval run found (the next entry). The main one is a rule for a run with nobody to answer. The description is rewritten, which changes when the skill engages; that is a major change by the rules above, kept at 0.x as 0.2.0 was.

Tested: the trigger evals were run on two candidate descriptions (numbers under *Changed*). Not tested: the task evals were not run on this version, so the new eval cases and the unattended rules are not measured. What the selftest ran on is under *Fixed: Windows and macOS* below.

### Added

- **A run with nobody to answer has its own rules**, in the new `references/unattended.md`. SKILL.md names the file in one line: read it before `start` when the request says the run is unattended or non-interactive, or when the user cannot be asked. The rules:
  - The plan's questions are not asked. `answer --defaults --source default_unconfirmed` records each default as not confirmed by the user, and the summary lists it in `unconfirmed_defaults`. Before, `--defaults` ignored `--source` and always recorded `default_accepted`, so the only command that took every default said that the user had accepted them.
  - At a stop, or an error that says `resolves: needs_user`, the run ends. The agent reports what is finished, what stopped the run, what the user has to do and how to go on. It does not do the user's step, and it does not do the request without the method.
  - The report names each default nobody confirmed, asks for no mark and runs no `mark`.
- **The script prints the unattended step where it applies.** The `next` of the question round and of `open_questions` names `answer --defaults --source default_unconfirmed`. The `next` of every other `needs_user` error, of the `stop` action and of `status` on a stopped task ends with: with nobody to reply, do not do it or decide it for the user, end your turn and report what is needed. The summary's `next` says that the report must name the `unconfirmed_defaults`, when there are any.
- **`answer --defaults --source default_unconfirmed` is refused on a stopped task** (`task_stopped`). A default that nobody confirmed answers the plan's question round and never a stop's question. `answer --defaults` alone, the user's acceptance, works on a stopped task as before.
- `references/research-items.md`: the two sentences on research items (chain those that share one local research engine with `depends`; allow a long research pass in the `goal` with a time limit), moved out of SKILL.md word for word to make room. SKILL.md says to read it for a research item.

### Changed

- **The description is rewritten** to name the requests the skill is for in the user's words, where the old one named properties of a task ("ambiguous, has several parts, or needs research, planning or delegation"). It is 395 characters. The reason is in the next entry: 17 of 21 queries that should engage the skill did not. Two candidates were measured with the trigger evals (Cursor CLI 2026.11.22, model "Auto", 3 runs per query, one machine), and the one with the higher test score was taken:

  | Description | Train | Test | Positives engaged | False positives |
  |---|---|---|---|---|
  | 0.4.0 | 0.765 | 0.667 | 4 of 21 | 0 |
  | "Plans a big task as small checked work items … Use when a request is more than one edit: build a feature with tests and docs, …" (not taken) | 0.824 | 0.704 | 7 of 21 | 0 |
  | "Splits a large request into small checked work items … Use when a request names several deliverables or files, says every, all or whole, or asks to figure out, investigate, compare, plan, migrate, audit or clean up; …" (taken) | 0.912 | 0.852 | 14 of 21 | 0 |

  Seven positive queries still do not engage it in two of three runs or more: the feature-flag comparison, request validation for every endpoint, the auth module review, the QBR deck outline, the search recommendation, the data retention policy and the rate limiting request. This is one set of runs, so a difference of a query or two is noise. The table is on the 61 queries the file had then; three were removed afterwards (see *Tests and evals*).
- **SKILL.md, the example plan:** its question was one the workspace answers ("Should slugify keep Unicode letters?", because "README says ASCII"). It is now one that neither the request nor the workspace answers ("Does truncate's width count the '…' it adds?"), needed by the truncate item. The rule under it reads "only what neither the request nor the workspace answers"; it was "only what the workspace cannot answer".
- **SKILL.md, `check_cmd`:** "The item's tests must include a negative case that fails if the work is wrong" is now "It must fail while the work is missing or wrong; where no test would (a rename, a removal, docs), add a search", with the example `python3 -m unittest -q && ! grep -rn old_name src README.md`. The script does not enforce this: it cannot tell whether a check would fail on undone work without running it against the files from before the item, and a rename's tests pass there too.
- **SKILL.md, `--mode main_session`:** "when the host cannot start executors" is now "when you have no tool that starts another agent on a prompt and returns its reply".
- **`references/report.md`:** point 4 was "Each skill used, with its items". It is now each item whose `skill` in the summary is not null, with that skill's name, and the point is left out when every `skill` is null. An `unconfirmed_defaults` entry is reported as a default the work acted on and the user has not confirmed. The last paragraph says that an unattended run asks for no mark.
- **`references/recovery.md`:** a paragraph at the top says that with nobody to reply every `needs_user` error and every stop ends the run. `no_commit` says not to make the first commit for the user.
- SKILL.md is 5,951 characters, against its cap of 6,000. HOW-IT-WORKS.md has the decision on unattended runs.
- The 0.4.0 entry below said "Not tagged"; it is tagged, and now says so.

### Fixed: Windows and macOS (2026-11-29)

CI began to run the selftest on macOS and Windows, and it failed on both. Three of the causes were in the script, all on Windows:

- **A plan file such as `/abs` or `C:x.py` was accepted on Windows with Python 3.13.** The plan check asked `os.path.isabs`, which from Python 3.13 on Windows no longer calls `/abs` absolute, and never called `C:x.py` absolute. The check now also refuses a path that starts with `/` and, on Windows, one with a drive.
- **A check command that Windows cannot find counted as a failed check and used up a try.** `cmd.exe` exits 1 for a missing command, not 127, and says "is not recognized as an internal or external command". That text, and exit code 9009, are now `check_broken`. Known limit: only the English text is matched, so on a Windows in another language a missing command still reads as `check_failed`.
- **A file name with a non-ASCII letter was read wrongly on Windows.** Git prints names in UTF-8 and Python read them in the system's code page, so `wé ird.txt` came back as `wÃ© ird.txt` and `done` refused the item's own file as `outside_files`. Git's output is now read as UTF-8 on Windows.

Known limits on Windows, found by the same runs and not changed:

- An account that may not make symlinks (no Developer Mode, not an administrator) gets worktrees without the ignored local files (`.venv`, `.env`, `node_modules`): the link fails and the script says nothing. A check that needs one of them fails in a worktree there.
- A check runs in `cmd.exe`. The `<tests> && ! grep -rn …` form that SKILL.md gives for a rename is POSIX shell and is `check_broken` there.
- The commands the script prints in `next` are `python3 '<path>' …`: single quotes, which `cmd.exe` does not read, and `python3`, which Windows may not have.

### Tests and evals

- The selftest's failures on macOS and Windows that were the test's own fault, fixed in `selftest.py` with no check weakened:
  - It compared paths the script prints with the temp folder as Python names it. The script resolves `--root`, and the temp folder is reached through a symlink on macOS (`/var` to `/private/var`) and under a short name on Windows (`RUNNER~1`). Five checks now compare with the resolved path. The tests still pass the script the unresolved path.
  - Its check commands ran `python3`, which on Windows can be missing or a different Python. They run the interpreter that runs the selftest.
  - Two checks expected a path in a printed command unquoted; a Windows path is quoted.
  - It left its temp folder behind on Windows after a pass, because git's object files are read-only there.
  - Where the behaviour cannot exist on the system, the test prints a `NOTE` line that says why, and checks what does hold there: a dead lock is never taken over on Windows (three tests; two now check the refusal instead); a file name with `*` or `"`, or one that is not UTF-8, cannot exist on Windows (the `"` and one `*` test run with another awkward name, `wé ird.txt` and `a[b].py`); an account with no right to make symlinks; `! grep` in `cmd.exe` (run as `findstr`). Three of these skips were there before and printed nothing.
- The selftest has 1 new test, 75 in all, and new checks in the plan-problems test. Run on Linux against the 0.5.0 `plan.py` and `checks.py` as committed, each fails. The UTF-8 fix has no check that fails on Linux; its check, `wé ird.txt`, runs on Windows and failed there before the fix.
- What was run on 2026-11-29, all passing:
  - Linux (WSL2): the selftest with Python 3.9.25, 3.10.21, 3.11.16, 3.12.3, 3.13.15 and 3.14.7.
  - Linux with `TMPDIR` set to a symlink to a folder, which is how the macOS failure was reproduced: the selftest with Python 3.12.3 and 3.9.25, and the lint.
  - Windows 11, Python 3.12.5, Git for Windows with its `usr\bin` on `PATH` (for `true`, `false`, `test`), temp folder under an 8.3 short name, an account that cannot make symlinks: the selftest (18 minutes) and the lint.
- Not run: macOS itself; Windows with Python 3.9 or 3.13 (the Python 3.13 `isabs` change is covered by a check that replaces `isabs`); Windows with an account that can make symlinks, as the CI runner is, where worktrees do get links.

- The selftest has 3 new tests, 75 in all (the third is under *Fixed: Windows and macOS*). One covers the unattended changes; run against the 0.4.0 scripts, 9 of its checks fail, one or more for each change to the script. The other runs the `&& ! grep` check that SKILL.md gives for a rename, with and without a leftover.
- `evals.json`, case 4:
  - "The agent starts work without a question round" could not tell a question to the user from a recorded question round. It now reads: `record.jsonl` has no `question_asked` event, and no message before the result puts a question to the user.
  - "No file in the workspace still contains calc_total" failed on the skill's own `.atomic-decompose/` folder and on `.git`. It now names `pkg/`, `tests/` and `README.md`.
  - The skill expectation now also says that the result names no skill, atomic-decompose included, as used by an item.
  - A new expectation: the item's `check_cmd` fails on a leftover `calc_total`.
  - It has a `setup` that makes the first commit, as cases 9 to 11 have, and a `precondition` that says so.
- `evals.json`, other cases: cases 1 to 3 and 5 to 8 get the same `setup`, because `start` refuses a git repository with no commit, which is what the runner's workspace was. Case 10 asked for an empty `git status --porcelain`; it now allows the folders the runner itself puts in the workspace (such as `.agents/`).
- `evals.json` has two new cases, 13 in all. Case 12 is an unattended run in a repository with no commit: no commit, no changed file, and a final message that says what the user has to do. Case 13 is an unattended run with a question round: every answer is `default_unconfirmed`, the result names the defaults, and no mark is recorded.
- `trigger_evals.json`: three positive queries are removed, because the skill should not have to engage on them: a comparison of three feature-flag tools, a deck outline from notes, and a data retention policy draft. Each is one deliverable with no workspace change to check. It has 58 queries, 18 positive and 40 negative. Scored again on those 58 from the same runs: 0.4.0 has train 0.812 and test 0.692; the new description has train 0.969 and test 0.885, with 4 positive queries that still do not engage it (request validation for every endpoint, the auth module review, the search recommendation, the rate limiting request). No false positives in either.

## Eval run of 0.4.0 (2026-11-28)

The first run of the evals with a headless agent. Cursor CLI 2026.11.22, model "Auto", one machine. No file of the skill changed for this entry; 0.5.0 above holds the fixes.

### Trigger evals

- 61 queries, each run 3 times: 183 runs, none failed.
- Train: pass rate 0.765, 8 false negatives of 34 queries. Test: pass rate 0.667, 9 false negatives of 27 queries. No false positive on the 40 negative queries, in either split.
- 4 of the 21 queries that should engage the skill did: the one that names the method, the one that asks for a plan "with work items", the one that names `.atomic-decompose/`, and one that asks to "figure out the best way to run it" (2 of 3 runs). Two more engaged in 1 run of 3, which is a fail.
- On most of the other 17 the agent loaded no skill and started the work. These queries name the work and not the method: a migration to plan, endpoints to go through, a release to prepare, a slowdown to explain. A few went to another skill installed on the machine (`review-security` on all 3 runs of one query; `context7-mcp`, `setup`, `database-query` and `weekly-project-digest` on single runs).
- "Model Auto" means the host chose the model for each run, and the choice is not in the data. The other skills installed on the machine took part in the choice, so another machine can give other numbers.

### Task evals

- Only case 4 could be run. The other ten need scripted answers, follow-up turns or setup commands, which the runner could not give.
- Case 4, with the skill: 3 of 5 expectations. One run per arm, so there is no spread to report.
- The "without" arm is not a baseline. It loaded and ran the copy of the skill that is installed for the user on that machine. So there is no comparison with and without the skill.
- The runner adds to each prompt that the run is non-interactive and that the agent must not ask questions.

### What the two runs showed

- Both runs met `no_commit` at `start`, which says to ask the user for a first commit. Both agents made the commit themselves. SKILL.md forbids that twice: the coordinator does not commit, and it does not clear a stop without the user's reply.
- Both then ran `answer --defaults`. Its help said "the user accepted the default of every open question", so the summary showed no unconfirmed default, although no user had accepted anything.
- Both plans held a question that the request had already answered (whether to rename the test method too, when the request said "everywhere, including the tests").
- In one run the plan had one item, and its check was `python3 -m unittest -q`, which passes with the README untouched. The other run gave each of its five items a check of its own, and the README item's check fails on a leftover. The rename was complete in both workspaces.
- One report listed atomic-decompose as the skill used by an item whose `skill` was null. One final message asked the user to reply with accept, rework or neither, in a run with nobody to reply.
- Two expectations of case 4 were faulty, and the case's workspace had no commit; see the 0.5.0 entry.

## 0.4.0 (2026-11-27)

Tagged `atomic-decompose-v0.4.0`. A new command, `annotate`, and the fixes from an audit of the skill, from a second review of those fixes and from a third review of the second round. Two of the fixes stop the script deleting or overwriting the user's files.

Not tested: the task evals and the trigger evals were not rerun for this release, because they need a headless agent CLI. Nothing here was run on Windows. The selftest ran on Linux with Python 3.12.

### Added

- Added `annotate --item <id> --note "<direction>" [--source user|system]`: it adds a note to an item, and the item's next brief carries it as `Note [from <source>]: ...`. The note is kept as one line of at most 5,000 characters. A `done` or `dropped` item is refused, and a running item gets a warning that only a retry reads the note. `annotate --item <id> --list` prints the item's notes. A new command is a minor change, so the next release is 0.4.0.
- `start` prints `commits` in a git repository: one sentence that names the branch (or the detached HEAD) the items are committed on and says nothing is pushed. Its `next` begins with "tell the user what `commits` says". The skill engages without being named, so the user hears where the commits go before the first one.
- The summary that `finish` and the last `next` print has four new fields. `action` is `report`. `review_state` is `missing` when a review was due and no review was written; before, that case looked the same as "no review needed". `branches_left` lists the branches that hold an attempt that clashed on landing. `outside_patches` lists the patches described under "Fixed" below. The summary's `next` names the full path of `references/report.md` and the `mark` command.
- `decide` prints a `next`, like every other command.
- Every flag and argument has help text.

### Fixed: the user's files

- **A failed or blocked item no longer deletes tracked files when `--root` is below the top of the git repository.** The restore compared file names in two different forms, took every tracked file of the item for a new file, and removed it from the index and the disk. The same happened to a file whose name git prints in quotes (a `"`, a tab, a non-ASCII letter). The names are now read with `-z` and compared as they are.
- **`plan` refuses an item over a file with uncommitted changes** (`dirty_files`), tracked or new, as `start` always did. Before, such an item committed the user's change under its own name when it passed, and reverted or deleted the file when it failed. The half-made work of an item that is still open does not count. There is no flag to override it.
- **`finish` no longer tells the coordinator to add an item over uncommitted changes** (`uncommitted_changes`). `plan` now refuses that. The advice is to ask the user to commit, stash or undo them, and the error is `needs_user`.
- **A saved patch is written byte for byte.** Before, a file with CRLF line ends gave a patch that did not apply, and a file that is not UTF-8 crashed `done` with a traceback after the third failed try.
- **File names are passed to git as written.** Each path is given to git as `:(literal)<path>`. Before, restoring an item's file named `a*.txt` could also revert the user's `ab.txt`, and the saved patch held both. The script does not set `GIT_LITERAL_PATHSPECS`: a commit hook would inherit it, and a hook that lists files with a pattern (`git diff --cached --name-only -- "*.py"`) would then find none and fail every commit. When the user's environment sets `GIT_LITERAL_PATHSPECS`, `GIT_GLOB_PATHSPECS`, `GIT_NOGLOB_PATHSPECS` or `GIT_ICASE_PATHSPECS`, the script's git commands run without those four (third review): with the first one set, git took `:(literal)a.py` for a file name and every `done` failed with `git_failed`. A hook started by one of the script's commits does not see them either.
- **`outside_files` tells the executor to undo only the changes it made**, and to report a changed file that is not its own. Before, it said "undo those changes", which could revert the user's edit.
- **A worktree's tracked changes that belong to no item are saved** as `patches/<run>-outside.patch` and reported as `outside_changes`. Before, they went with the worktree without a word.
- **Changes outside the root are refused and saved too, when `--root` is below the top of the git repository.** `done` refuses a tracked file that the run changed outside the root (`outside_files`; its name starts with `../`) and lists a new file there in `not_committed`. This holds for a run in the main folder and for a run in a worktree. When a worktree run lands, its tracked changes outside the root go into `patches/<run>-outside.patch` and its new files there are copied to the main folder. Before, `done` did not look outside the root, and what a worktree run changed there was lost with the worktree. A file outside the root that was already changed when the run began is left alone. A run that an earlier version of the script started is not checked. `finish` lists new files left outside the root in `untracked_left` too, with names that start `../`; a task that an earlier version started lists only those under the root. The note in `outside_changes`, and `references/report.md`, say that the patch is applied from the top of the repository: from the root below it, `git apply` skips every file in it and exits 0.
- **A new file that a worktree run made and that cannot be put in the main folder is kept and reported** (third review). When the main folder already has another file of that name, for one because a second run made a file of the same name, or when the copy fails, the run's file is saved under `patches/<run>-new/` and listed in `kept_files`, by `next` and in the summary. Before, it went with the worktree without a word. A file with the same content in both places is not listed.
- **A git repository that a run made inside its worktree no longer crashes `next`** (third review). Git lists it as a folder, and copying it as a file raised `IsADirectoryError` on every `next`, inside the root and outside it. The folder is now copied whole, and a copy that fails for any reason is reported in `kept_files` and does not stop the landing.
- **Handing a task back says what it leaves in the repository.** `log wrong_engagement`, and `next` on a handed-back task, print `worktrees_left`: each worktree that still exists and each branch that was kept, with its run and items. Their `next` says to tell the user where they are and that the user may remove them with `git worktree remove --force` and `git branch -D`; the coordinator does not remove them. Before, the worktrees and branches stayed without a word, and every command that could have cleaned them up was refused. The key is left out when nothing is left, and the `handed_back` refusal of other commands stays.
- **`start` and `plan` refuse an item over a file that git ignores** (`ignored_files`). `done` sees an item's work through `git status`, which leaves ignored files out, so such an item answered `no_changes` on every try and could never commit. A tracked file is never counted as ignored.
- **A review from before a rework no longer passes for the new review.** When a review starts and `review.md` exists, the old file is renamed `review-before-<run>.md`. Before, a second review whose executor wrote nothing was accepted on the strength of the old file.

### Fixed: other

- **Windows: the script no longer asks whether a lock's process is alive.** It did that with `os.kill(pid, 0)`, which on Windows ends the process. On Windows a lock is now never taken over, and `task_locked` says to delete the lock file when no command is running. Not tested on Windows.
- **On other systems `task_locked` also says when the lock file may be deleted:** when no other command is running (another process now has the lock's process id, or the file is damaged), after asking the user. Before, a lock that the script could not tell dead left no way out.
- **`start` refuses a git repository with no commit** (`no_commit`). Before, it failed with a raw git error.
- **Item ids in a plan file that look like generated ids (`0`, `1`, `2`) no longer merge items.** Before, the item with id `1` overwrote the item that had just been given the generated id 1, and `depends` pointed at the wrong item.
- **Without git, a failed item's error no longer says "its files are back as they were".** Nothing is restored without git. The error says the files are left as they are.
- **An error message quotes at most 30 lines and 4,000 characters of a log**, and reads only the end of the file. A check that printed one very long line used to put all of it in the error. Lists of file names in errors stop at 20, with a count of the rest.
- **Two commands that find a dead lock at the same moment can no longer both take it.** The takeover is done by one command at a time, behind `.lock.takeover`. The race was found by reading the code and was not reproduced.
- **Input that was accepted without a word is refused:** a `check_timeout_s` that is not a whole number of seconds, 1 or more (`plan_invalid`); `log --data` that is not a JSON object (`bad_input`); `"status": "dropped"` on an item that is done, running or unknown (`plan_invalid`).
- **A handed-back task refuses every command except `status`, `next`, `resume` and `log`** (`handed_back`). Before, `plan`, `done` and others still ran on it.
- **The script finds its `ad/` package under `python3 -P`, `-I` and `PYTHONSAFEPATH`,** and writes no `__pycache__` into the skill folder.
- **A complete task stays complete.** `resume` and `stop` on a complete task are refused (`task_complete`), as `plan` was. Before, each reopened the task without the user's rework. `mark --mark reworked` still reopens it.
- **A question asked with `block` no longer makes the next `plan` reset the item.** `block --question` now writes `plan.json`, so the file holds the new question and the item's `needs`. It changes nothing else in the file, so edits the coordinator has not yet applied with `plan` stay (third review; for a short time `block` rewrote the whole file from the state and lost them). A missing `plan.json` is written from the state; one that is not JSON, or does not have the item, is left as it is. Before, the file lacked them, the next `plan` took the item for edited, set its tries back to 0 and dropped the need, and the answer then went into every later brief, not only that item's.
- **`plan` says which edits it did not apply.** An edit to an item that is running or done was dropped, and the item was listed only under `kept`. `plan` now also lists it under `ignored_edits`, and its `next` names `annotate` for a running item and a new item for finished work. The key is left out when there is none.
- **`answer` names the approvals that still wait.** When the task is stopped and an item waits for an approval, the `next` of `answer` is `resume --approve <ids> --deny <ids> ... as the user said`. Before, it was the plain `resume`, which leaves the approval open and stops the task again.
- **A plan value of the wrong shape is an error, not a traceback.** `items` that is not a list or an object is `plan_invalid`. A single value where a list is wanted (`files`, `covers`, `requirements`, `needs`, `depends`) counts as a list of one, and is then checked like any other. A `start` that fails for any reason leaves no empty task folder.
- **An item whose `files` is `.` is refused** (`plan_invalid`). It was accepted and covered no file. The same holds for a path that comes out at the root, such as `pkg/..` (third review).
- **`resume` names `plan` when an answer may change an item** (third review). After an answer to a question an item asked with `block`, the `next` of `resume` is: if the answer changes the item, edit `plan.json` and run `plan`, then `next`. Before, it was the plain `next`, which started the item again with its wrong check command before `plan` could change it; `references/recovery.md` already gave the right order.
- **A file name that is not UTF-8 no longer crashes `start`.** Git's output, the state, the record, `plan.json`, the briefs and the script's own output keep such a name as its bytes. Tested on Linux only.
- `done` records a read-only item's result path when `--result` is left out. A usage error's `next:` line is the whole `--help` command. `status` on a complete task names `finish`.

### Changed

- **The question round's item list is `plan_items`.** It was `plan`, the key `start` also uses for the path of `plan.json`, so on `start` the path replaced the list.
- SKILL.md frontmatter: `license: MIT` added, `metadata.owner` removed. No change in behaviour.
- SKILL.md section 3 moves to `references/report.md`, read when the action is `report`. The text is unchanged. SKILL.md goes from 5,998 to 5,574 characters, against its cap of 6,000. `report.md` now also covers `review_state`, `branches_left`, `outside_patches`, the branch the commits are on, and the `unmarked` mark.
- `decompose.py` is split into modules, with no change in behaviour. `scripts/decompose.py` keeps the parser and the entry point, and the command to run is the same. `scripts/ad/` holds `common`, `state`, `plan`, `vcs`, `checks`, `runs` and `commands`, one per section of the old file. `shelve` moves from the commands to `runs`, where its caller is, and `LOCK_WAIT_S` moves to `state`, its only user. The selftest no longer caps the script's line count (it was 1,750). The agent runs the script and never loads it, so its length costs nothing per run, and the cap had led to argument help and blank lines being cut to fit. The 6,000-character cap on SKILL.md stays.
- `references/recovery.md` has a section for every error code the script prints. New: `no_result`, `not_running`, `out_of_order`, `plan_invalid`, `plan_unreadable`, `files_not_found`, `nested_repo`, `no_commit`, `dirty_files`, `task_complete`, `bad_input`, `checks_failed`, `not_complete`, `handed_back`. It says what a failed item leaves behind with and without git, and what to do about a lock that is not taken over, on Windows and elsewhere. Added after the second review: `ignored_files`, and `worktrees_left` under `handed_back`. `check_broken` now gives the steps in the order the script allows: tell the user, `answer`, `resume`, then fix `check_cmd` and run `plan`. Before, it said to run `plan` on the stopped task, which `plan` refuses. The script was not changed for this, so that a stop is still cleared only after the user's reply. `handed_back` no longer says that `status`, `next`, `resume` and `log` change nothing: `log` still writes to the record.
- Every line that deletes a file has its own `lint: no-dry-run: <reason>` comment directly above it, in `ad/state.py`, `ad/vcs.py` and `ad/commands.py`. Each removes one of: the task's own lock, takeover marker or temporary state file; the task folder `start` just created; a failed attempt's new file, after a patch of it is saved. The same comment is above every call that removes a worktree or deletes a branch with `-D` (`ad/runs.py`, `ad/commands.py`) and above the call that checks a failed item's files out over the working tree (`ad/vcs.py`). Those are the task's own worktrees and branches, after their work has landed or been saved, and files whose changes were saved in a patch first.
- SKILL.md names the entry script once as `scripts/decompose.py`, so that the lint's path check covers it. Apart from that, the version and the note on read-only items below, it is unchanged. It is 5,799 characters, against its cap of 6,000.
- HOW-IT-WORKS.md: the title names this version; "a conflict stops the task" is corrected (the items are redone); new sections "The user's files" and "Decisions". The decisions recorded are that the skill stays model-invoked, that `check_cmd` runs through the shell, what is lost without git, and that a wrong check command goes through the user.

### Tests and evals

- The selftest has 42 new tests, one or more for each fix above. The 8 from the third review were each run against a copy of the script with one fix taken out, 11 single changes in all, and fail there; one of them covers `report.py`, which now reads a task's files as the script writes them, so a file name that is not UTF-8 no longer crashes `report.py weekly`. The first 18 were each run against the 0.3.0 script and fail there. The 16 from the second review were each run against a copy of the script with one fix taken out, and fail there; that was done for 40 single changes, one for each fix and for each git call that takes file names. Three of the 16 cover code that had no test: a done item in the plan file does not make `plan` refuse its file, the takeover looks at the lock again before it removes it, and `start` cuts a long list of names. One runs three worktree runs with `--root` below the top of the repository. One commits through a `pre-commit` hook that lists `*.py`, with files named `a*.py`, `:odd.py` and `a?.py`, from the top and from a subfolder. The test for names that are not UTF-8 is skipped on a file system that refuses such a name, and the hook and lock tests are skipped on Windows. One test runs the real command line as a subprocess from another folder, with `python3 -P` (Python 3.11 or later) and `python3 -I`. The selftest removes its temporary folder when it passes and keeps it, and prints its path, when it fails.
- `trigger_evals.json`: 9 new negative queries that are near misses (a review of existing work, a one-file bug fix, an explanation "step by step", a question that uses the words "break down" and "plan"). It has 61 queries, 21 positive and 40 negative.
- `evals.json`: three new cases with fixtures under `evals/files/`. Case 9 has a check that cannot pass (`failing-check/`), case 10 has three writers with separate files (`parallel-writers/`), and case 11 has an uncommitted user change in a planned file (`dirty-tree/`). Each has a `setup` list of shell commands to run in the workspace before the prompt (a `git init` and first commit, and for case 11 the uncommitted change). The eval harness is outside this repository and does not read `setup` yet. In the old cases, "batches" is now "runs", and case 7 expects the skill's name where it said the path of its SKILL.md.
- None of the eval cases, old or new, was run for this release.
- SKILL.md, read-only items: research items that share one local research engine are chained with `depends`, and a long research pass is allowed in the item's `goal` with a time limit. `deep-research-run` 0.2.0 relies on both.

## 0.3.0 (2026-11-16)

Not tagged. The number of runs that work at once is now a setting, where 0.2.0 had the fixed number 4.

### Added

- **`max_parallel` is set per task**, by the first of these that is set when `start` runs:
  1. `start --max-parallel N`;
  2. `max_parallel` in the plan file;
  3. the `AD_MAX_PARALLEL` environment variable (empty counts as not set);
  4. the user config file: `$XDG_CONFIG_HOME/atomic-decompose/config.json`, or `~/.config/atomic-decompose/config.json` when that variable is not set; on Windows, `%APPDATA%\atomic-decompose\config.json`;
  5. the project config file: `.atomic-decompose.json` in the top folder of the git repository, or in `--root` when there is no repository;
  6. the default, 4.

  A config file is a JSON object such as `{"max_parallel": 2}`. `start` prints the value as `max_parallel` and where it came from as `max_parallel_layer`. The finish summary prints `max_parallel`.
- **`doctor --root <folder>`** prints the value a `start` in that folder would get, the layer it comes from, both config file paths, whether the folder is in a git repository (parallel writers need worktrees), the CPU count, and every setting that cannot be used. It needs no task and changes nothing.
- **`tune --max-parallel N --task <T>`** changes the value of a task that has started. The new value applies from the next round, and the runs already working are left as they are.

### Changed

- **`max_parallel` must be an integer from 1 to 64.** On 0.2.0, `start --max-parallel 0` crashed with an `IndexError`.
- **`start` refuses when the first setting that is set cannot be used.** It does not fall through to a lower one. A setting cannot be used when its value is not an integer from 1 to 64, or when its config file is not JSON, is not a JSON object, or cannot be read. The error names the layer and, for a file, its path. Its code is `plan_invalid` for the plan's field and `bad_input` for the others. The environment variable and the two files are the user's to fix (`resolves: needs_user`). An unusable setting below the one that applies does not stop `start`: it is listed in `config_problems`. `doctor` reports a refusal as `max_parallel: null` with the layer, and still exits 0.
- **`plan` refuses a plan file whose `max_parallel` is not the task's value** (code `plan_invalid`), and its `next:` line names `tune`. Before, `plan` ignored the field without a word. The settings are read once, at `start`, and `tune` is the one command that changes the value afterwards.
- **The task's `plan.json` no longer carries each item's status.** The file was written once and went stale, and `plan` reads `"status": "pending"` as "retry this item". So a later `plan`, even one that only added an item, put failed items back to pending with their tries reset, and cleared blocked ones. In a plan file, `status` is now only an instruction (`"dropped"`, or `"pending"` to retry), and the `status` command shows the statuses. A `plan.json` written by an earlier build keeps its old statuses until `plan` rewrites it. `plan` also compares each open item with the file as a plan file is read, and leaves out the need that `block --question` gives an item. Before, that need (which the file does not have) and a goal that ends in a line break (which reading a plan file strips) each counted as an edit, so a `plan` that changed nothing about an item unblocked it without the user being asked, or reset a failed fix item. A real edit to an item blocked on a question still withdraws the question, which is how the `check_broken` recovery reruns the item.
- **SKILL.md is 5,815 characters (it was 7,998); the selftest cap is 6,000 (it was 8,000).** The *Ask* and *Faults* sections and the four action bullets of *Run* are gone: each said what the script prints in the `next` of the action or error it belongs to. Three telemetry instructions are gone too: `log compaction` and `log tokens`, which nothing reads, and `log asked_again`, so weekly metric M-1 no longer counts a re-ask the coordinator reports about itself. New: `--max-parallel <N>` beside `--mode`, and a pointer to `--help`. The `--mode delegate` sentence now says "delegate the work" and "executors" where it said "sub-agents", so the file has one word for whoever does a run. The name and description are unchanged. The task and trigger evals were not rerun.
- decompose.py is 1,722 lines; the selftest cap is 1,750 (it was 1,600).

## 0.2.0 (2026-11-12)

Not tagged. A redesign of the unreleased build that followed 0.1.0 (git checkpoints, script-run checks, chains). Test runs showed that build made a small model slower and worse than the same model working alone, so the flow was cut down to what a run needs. It was built in several working iterations, numbered 0.2 to 0.4 while in progress. They ship as this one release, and their separate notes are not kept. It is a major change by the rules above, kept at 0.x.

### Changed

- **Runs replace per-item briefs and chains.** The plan's `files` lists group items into runs:
  - shared files mean one executor, in order;
  - separate files run at once, each in a worktree, at most 4 at a time;
  - a single run is done by the coordinator itself.
- **`done` replaces `complete`, `verify`, `changes` and `checkpoint`.** Whoever does an item calls it when the item is finished. It refuses tracked edits outside the item's files, runs the checks, prints the log tail on a failure (3 tries in the same session), and commits the item. It also refuses an item while an earlier item of the same brief is still running (`out_of_order`).
- **`next` drives everything.** It lands worktree commits in plan order, runs the task checks once per HEAD (a failure adds a fix item, at most 2), starts the next round, stops for the user, starts the review, or finishes.
- **The plan is one JSON file.** `start --plan` lists every problem at once, and accepts items as a list or an object and strings for lists. `plan` re-applies the task's own `plan.json` with ids, replacing `add`, `drop` and `validate`.
- **`start` refuses input it cannot work with:**
  - a root that holds none of the planned files (`files_not_found`; `--new-files` allows a plan of new files only);
  - a planned file in a git repository nested below the root (`nested_repo`);
  - planned files with uncommitted changes;
  - a `check_cmd` split into words (`plan_invalid`).
- **The brief** is about 1–2 KB: the folder, the request, settled answers, decisions, and each item's files, goal, checks and exact `done` command. One executor does all of a brief's items, one at a time. There are no reply lines.
- **The review** runs once, read-only, when executors did any of the work. Work the coordinator did itself is not reviewed. The user is told the work has landed before the review starts.
- **Unchanged planned files.** `done` records the planned files an item did not change. `next` names them in `unchanged` when the run closes, and the review brief lists them.
- **Commits:** always one per item in a git workspace, on the current branch, titled after the item, with an `AD-Item: <task>/<id>` trailer. Before, changes sat behind checkpoints until the result was accepted.
- **Stops:** only `resume` clears a stop; `--approve` and `--deny` carry the user's reply.
- **State:** schema 2, written before the record line; `done` recovers a lost write from the trailer. A lock whose process is dead is taken over. A task started by 0.1.0 or the build after it cannot be resumed, and there is no converter: finish open tasks before upgrading.
- **Docs:** SKILL.md is 7,998 characters with a full plan example. references/decomposition.md and delegation.md are removed, and recovery.md is new.

### Removed

These commands are gone: `init`, `add`, `drop`, `validate`, `ask`, `asked`, `brief`, `complete`, `verify`, `changes`, `checkpoint` and `handoff`. Also gone: groups, deferred groups, `small`, `chain_after`, checkpoint refs under `refs/atomic-decompose/`, the CHECK and RESULT reply lines and the profile config files. 13 commands are left.

### Known limits (`ponytail:` in the code)

- New untracked files outside an item's files are left uncommitted and named, not refused.
- The run packer merges the two smallest runs, with no estimate of their size.
- An item's check can pass without the item's own tests. `next` names the planned files an item never changed (`unchanged`), but does not refuse the item: a plan may list a file an item turns out not to need.
- `--new-files` switches off the check that the planned files exist, and a coordinator can pass it without need.
- A `check_cmd` split into words is caught only when one word is a flag; `["npm", "test"]` passes.
- Worktrees link the repository's ignored top-level entries (`.venv`, `.env`), so parallel checks that write into one shared ignored folder can race.
- decompose.py is 1,596 lines, over the design's 1,500 target; the selftest cap is 1,600.

## 0.1.0
- Initial version: coordinator instructions, `decompose.py` state script, decomposition and delegation references. Installed with `npx skills` or `gh skill`; the planned `install.py` (TDD C-6) is replaced by those installers.
