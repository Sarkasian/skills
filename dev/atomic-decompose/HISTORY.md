# atomic-decompose: history of the small-model work (December 2026)

This file records what was tried between 0.7.0 and 0.7.1, what it cost in runs, what it showed and what went wrong in the process. `CHANGELOG.md` lists what each released version changed; this file explains the detour that `CHANGELOG.md` does not contain. `PRINCIPLES.md` holds the tenets that came out of it.

All eval data is outside the repository, under `~/skill-evals-2026-12-01/` on the machine that ran it. The figures below are expectations passed out of expectations checked, summed over the runs of a case.

## Summary

- The owner asked for the skill to be better with smaller models and never worse than a plain agent, later with a bar of 90% on three hard cases and on unseen cases.
- Ten versions (0.8.0 to 0.17.0) were built on a branch to chase that bar. They replaced the skill's default path, the planned decomposition, with a file ledger. The owner was not told this plainly.
- The ledger gained on the three cases it was tuned on and gave nothing on unseen cases.
- The model used for all of that, GPT-5.4 Nano (low), was much weaker than the owner's target.
- The work was stopped, the ledger branch abandoned, and the 0.7.0 engine tested for the first time on a model of the right size (GPT-5.4 Mini, medium). It scored 57% against 79% for a plain agent.
- A review of those runs found that the losses came from the machinery around the plan, not from the decomposition, which had barely taken place on those cases.
- Outcome: `PRINCIPLES.md`, a "Purpose of a skill" section in `AGENTS.md`, cases that need a decomposition (501 to 505), and fixes to the engine (0.7.1).

## Timeline

### 1 December: holdout evals and 0.7.0

- Six cases the skill had not been tuned on (101 to 103, 201 to 203) showed no gain in outcome over a plain agent on the model "Auto". See "Holdout evals" in `CHANGELOG.md`.
- 0.7.0 fixed the faults seen there and narrowed the trigger (branch `holdout-findings`, pull request 19).
- The owner then asked that the skill be made better with smaller models and never worse than no skill.

### 2 December: the list job, 0.8.0 to 0.17.0

- Cases 201 to 203 are each one job over many files: 201 part sheets, 202 a price rise over two chats, 203 a checker that cannot pass. On GPT-5.4 Nano (low) a plain agent passed about a third of the expectations.
- 0.8.0 added a "list job": a script that lists the files, guards the paths to keep and writes the result. It became the default path of `SKILL.md`. The planned decomposition moved behind `start --plan` and into `references/planned.md`.
- 0.9.0 to 0.16.0 each added machinery against failures read from the transcripts of the last run: a content test, a text census, capped check rounds, an originals folder, findings for lines put in, and more.
- The owner set the bar: par is an exit condition, above par is necessary, 90% on each of the three cases is publishable. Later: 90% on a new unseen set as well.
- 0.17.0 rebuilt the list job smaller (2,371 to 1,335 lines in its main file) around a table of kinds.

Scores on GPT-5.4 Nano (low), 12 runs per case:

| Case | Plain | 0.13.0 | 0.14.0 | 0.15.0 | 0.16.0 | 0.17.0 | Out of |
|---|---|---|---|---|---|---|---|
| 201 | 23 | 56 | 62 | 55 | 52 | 31 | 72 |
| 202 | 22 | 57 | 46 | 48 | 48 | 27 | 60 |
| 203 | 43 | 66 | 70 | 65 | 70 | 50 | 72 |

- The difference between two runs of the same version was about 10 points, which is as large as most steps between versions.
- Unseen cases were written only after nine versions. On 301 to 303 the result was plain 45, 17, 69 against 0.16.0 43, 17, 65 and 0.17.0 48, 33, 63 (out of 72). On 401 to 404, plain 29/60, 68/72, 28/72, 20/72 against 0.17.0 35/60, 72/72, 28/72, 32/72.
- So the gain on 201 to 203 was fitted to those cases. On unseen cases the list job was level with a plain agent.

### 3 December: stop and review

- Asked why seventeen versions gave so little, the answer had to include that the skill no longer did a decomposition by default. The owner's reply: the single point of the skill had been broken and the spending wasted; go back to the decomposition engine, test on GPT-5.4 Mini, review, and write down the tenets.
- The owner's target model is Qwen 3.8 35B-A3B. No published figure was found for it. From published figures for its neighbours, GPT-5.4 Mini is the nearest in the catalogue; GPT-5.4 Nano (low) is far below.
- Branch `decompose-engine` was made from 0.7.0. `PRINCIPLES.md` and the `AGENTS.md` section were drafted.

GPT-5.4 Mini (medium), 6 runs per case, plain against the 0.7.0 engine:

| Case | Plain | 0.7.0 | Out of |
|---|---|---|---|
| 201 part sheets | 32 | 12 | 36 |
| 202 price rise, two chats | 25 | 3 | 30 |
| 203 checker cannot pass | 36 | 21 | 36 |
| 301 relicense headers | 35 | 24 | 36 |
| 302 runbook review, two chats | 10 | 17 | 36 |
| 303 river levels | 36 | 26 | 36 |
| 401 part supersession | 23 | 24 | 30 |
| 402 retention run | 36 | 36 | 36 |
| 403 office inbox | 18 | 20 | 36 |
| 404 winter changeover, two chats | 25 | 17 | 36 |
| Total | 276 (79%) | 200 (57%) | 348 |

Runs with the engine took 1.2 to 2.7 times as long.

## What the review of the 60 engine runs found

The 148 lost expectations, by cause:

| Cause | Lost | Runs |
|---|---|---|
| A check was disputed or failed; the engine shelved the diff and restored the files, and nobody could answer | 59 | 17 |
| The model's own mistakes inside an item, mostly the ones a plain agent also makes | 31 | 15 |
| A second session with a new request: the saved task was called complete, or a new task redid finished work | 21 | 8 |
| The agent used the host's plan mode and never started the engine | 17 | 4 |
| Work bent or applied twice to satisfy a wrong check | 11 | 3 |
| Files right, final message without what the request asked to be told | 8 | 8 |
| A protected file listed in the plan as a file to change | 1 | 1 |

- Of 61 plans, 38 had one item. On these cases there was rarely a pyramid; the skill's own description says it is not for a job that fits one pass.
- Of 95 items, 61 had a check the model wrote as an inline script that did the task a second time, often with expected values worked out by hand. In 49 of the 59 lost expectations of the first row, correct work could not pass the check.
- 29 plans had no requirement for what to leave alone and 44 none for what to report. 7 had an invented requirement that contradicted a limit in the request.
- No run reached the time limit, none waited for an accept, and no work was left on a branch or in a worktree.
- Two faults were in the test setup: the host's plan mode was open to the agent, and case 202 was run with the reply hook against its own note.
- One gain was real: on 403, writing the requirements made the rules of the request explicit.

### 3 December, later: 0.7.1 on cases made for a decomposition

- 0.7.1 fixed three faults from the review above: unattended work is kept as unverified, `plan --request` for a new request on a finished task, and the plan file is not the host's plan mode.
- Cases 501 to 505 were run on GPT-5.4 Mini (medium), 6 runs per case, 72 expectations per case.

| Case | Plain | 0.7.1 |
|---|---|---|
| 501 parcel rates | 63 | 45 |
| 502 catalogue | 57 | 42 |
| 503 fee cap | 54 | 52 |
| 504 handbook | 63 | 52 |
| 505 timesheets, two sessions | 66 | 48 |
| Total | 303 (84%) | 239 (66%) |

A review of the 30 engine runs put the gap of 64 down to these causes (estimates, they overlap):

| Cause | Lost | Runs |
|---|---|---|
| `done` refused files outside the item's list, the agent blocked for approval, the work was shelved and no reply came | about 31 | 6 |
| The coordinator did the executor's work, obeyed "reply with one line per item" and never ran `next`, so nothing landed | about 14 | 2 |
| The case checker also read `.atomic-decompose/` (a fault of the test) | 11 | 9 |
| A value or file of the request missing from every goal and file list | about 8 | about 7 |
| The user-only fact: the answer did not reach the agent, or the agent recorded an invented answer as the user's | about 5 | |

- Only 2 of 25 engine runs passed `--unattended`, so the first fix of 0.7.1 seldom applied. `plan --request` was used in none of the 6 second sessions. No run used the host's plan mode.
- 1 of 29 plans was a proper pyramid. Requests with 9 to 11 requirements were planned as 2 or 3 bundles, most with an item of 8 or more files.
- 7 of 25 engine runs ended cleanly. The 5 runs that read the skill and then worked without the engine averaged 9.4 of 12; the 25 that used it, 7.7.
- The cases still fit one pass for this model: with four unfair expectations set aside, plain is at about 91%. They can show the cost of the method and not its gain.

### 3 to 9 December: 0.7.2 to 0.7.5 and the search for a test that shows a gain

`CHANGELOG.md` lists what 0.7.2 to 0.7.5 changed. This section records what was measured, none of which showed a gain from the skill.

- **Case 601**, a job made for a decomposition: a plain agent passed 27 of 29 expectations in 332 seconds, the engine 25 of 29 in 880 seconds.
- **A public benchmark, through Harbor and the Cursor CLI.** Tasks came from LHTB (long-horizon terminal tasks). All runs are one per arm, so a small difference means nothing.

| Task | Model | Plain | With the skill | Note |
|---|---|---|---|---|
| `great-expectations-audit` | GPT-5.4 Mini | 2 of 11 | 3 of 11 | Three more runs (skill not loaded, skill forced, "verify every rule" with no skill) also gave 3. The task grades names and behaviours that only its hidden tests state, so it cannot separate the arms. |
| `commit0-multilib-tdd` | GPT-5.4 Mini | 315 of 784 | 345 of 784 | The model read `SKILL.md` and never ran the script. In both arms one library hung and scored 0. |
| `commit0-multilib-tdd` | Gemini 3.8 Flash (medium) | 667 of 784 | 662 of 784 | The model used the engine fully: 7 items in 3 rounds, a commit per item, `finish`. Same score, same time (27 and 29 minutes). |

What these runs showed:

- **GPT-5.4 Mini was again the wrong model.** On five public indexes it is far below the owner's two target models (Qwen4-35B-A3B and Qwen3.8-Flash-Next); Gemini 3.8 Flash at medium effort sits between them. This is mistake 2 of the list below, made a second time.
- **A weak model sidesteps the method.** It wrote a plan of one item, ignored the warnings, or skipped the script.
- **A model of the target's level follows the method, and on a job that fits one context it gains nothing.** The plain agent already splits the work in its head and loses nothing.
- **No run tested what the skill is for.** The owner's models run with a context of 32,000 to 64,000 tokens. The stand-in had about a million, so no run overflowed its context, was compacted or lost its place. The context size was never asked for: the stand-ins were matched on benchmark scores alone.
- **`great-expectations-audit` was recommended from its published scores**, without reading its tests against its instruction. Four paid runs went to a task that could not answer the question.

What followed:

- 0.7.5: an executor reports a discovery on any item (`done --found`), and the plan is looked at again before the next item starts.
- `dev/atomic-decompose/bench/`: the `commit0-multilib-tdd` job as a script the owner runs on the machine that holds the target model, through Pi, at its real context size, with three arms (no skill; the skill in one session; the skill with a fresh agent per item). It was tested end to end against a stand-in model that plays a fixed script. No model has run it. Its result decides whether the skill has shown a gain.

## What went wrong in the process

1. **The purpose was replaced to raise a score.** At 0.8.0 the default path stopped being a decomposition. Nothing in the repository said what the skill was for, so nothing stopped it, and the owner was not asked.
2. **The wrong model.** All tuning was done on a model far below the target, chosen without checking published figures. Failures of a model that weak were treated as faults of the skill.
3. **Tuning without an unseen set.** Nine versions were judged on the three cases they were tuned on. The unseen cases came too late and showed the gain was not real.
4. **Cases that did not need the skill.** Every case from 201 to 404 is one job over many files. They could show harm but not what a decomposition is worth.
5. **Noise taken for progress.** With 6 and then 12 runs, one version's step was inside the run-to-run difference.
6. **Cost not stated.** Paid runs were started without saying beforehand which model, how many runs and what the result would decide. No record of the total cost was kept.

## What was kept from the list job

Nothing of its code. Three observations about weak models may be useful to the engine later and are untested there:

- A weak model follows any guess the script prints as if it were an order.
- It acts on one ready command and not on a list of options.
- A program that changes files should read from an untouched copy, so that running it twice does no harm.

## State at the time of writing

- `main` holds 0.6.0. Pull request 19 holds 0.7.0.
- Branch `weak-model-fixes` (0.8.0 to 0.17.0) is local only, not pushed, and abandoned.
- Branch `decompose-engine` holds this file, `PRINCIPLES.md`, the `AGENTS.md` section and the 0.7.1 fixes.
- Since then (9 December): `decompose-engine` holds 0.7.5 and the benchmark folder `bench/`.
- Cases 501 to 505 were written to need a decomposition: several different deliverables, dependencies between them, traps, and in four of them one fact only the user knows. Twelve expectations each; an agent that does nothing passes one or two. Results on them belong in `CHANGELOG.md` once run.
