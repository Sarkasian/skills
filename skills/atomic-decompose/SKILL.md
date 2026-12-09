---
name: atomic-decompose
description: "Runs work too large for one pass as small checked items from saved state, asking its open questions once. Use when the work has many items that each need judgement, will span sessions, or the user asks to plan, check or track it item by item; or to resume .atomic-decompose/. Not for a job that fits one pass, even over many files, or one edit, fix, fact, command, explanation or summary."
license: MIT
metadata:
  version: 0.7.5
---
# Atomic Decompose

You plan and ask; the script runs the work. `ad` is `python3 <dir>/scripts/decompose.py` (`<dir>` is this file's folder), and `<T>` is the task folder `start` prints. Every command prints JSON with a `next` field: do what it says. On `ERROR [code]`, do its `next:` line; if that is not enough, read that code's section in `references/recovery.md`.

**Nobody to answer** (the request says the run is unattended or non-interactive, or you cannot ask the user): read `references/unattended.md` before `start`.

## Continuing a task

After compaction, or in a new session with a folder under `<workspace>/.atomic-decompose/`, run `ad status --task <T>` and do its `next`. For several folders, or a request the saved task does not cover (new work, never answered by "complete"), read `references/continuing.md`. If the user says this method should not have engaged, run `ad log wrong_engagement --task <T>`.

## 1. Plan file

The plan is a JSON file for `ad start`, not the host's plan mode: never call `switchMode` or `createPlan`, and confirm nothing with the user before `start`. Read only what the plan needs. Do these six steps in order, then write the file in a temp folder outside the workspace:

1. **Question.** `question`: the one question the finished work answers with yes.
2. **Requirements.** `requirements`, numbered R1, R2 and so on: one per separate ask, including each thing to leave alone and each thing the user wants to be told.
3. **Parts.** Split the answer along ONE dimension (by deliverable, by sub-question, by source group or by step), never a mix, and start each item's `title` with its part.
4. **Items.** Split each part until every item is atomic: one deliverable; a `goal` that can be read alone (it is all the executor gets: write in the facts you looked up, or name the sources to read); a check that fails while the work is missing or wrong; small enough for one executor in one sitting (a few files to change, a dozen documents to read).
5. **Test the split.** No two items do the same work. Every requirement has an item that `covers` it, and every item a requirement. `depends` names the items whose result an item needs.
6. **Last item.** When the result is one document or one release, a last item assembles it and `depends` on the parts.

```json
{"question": "Is release 2.4 done, api/v1/ untouched, the changelog written?",
 "requirements": ["CSV export", "retry on timeout", "remove --legacy", "leave api/v1/ alone", "changelog", "tell me what was skipped"],
 "protect": ["api/v1/"],
 "check_cmd": "pytest -q",
 "items": [
  {"title": "Export: to_csv", "covers": ["R1"], "files": ["app/export.py", "tests/test_export.py"],
   "goal": "Add to_csv(rows, path): header from the keys of rows[0], None as '', no rows: no file. Tests: class ToCsv.",
   "check_cmd": "pytest -q tests/test_export.py"},
  {"title": "Client: retry", "covers": ["R2"], "files": ["app/client.py"], "goal": "...", "check_cmd": "..."},
  {"title": "CLI: remove --legacy", "covers": ["R3"], "files": ["app/cli.py"], "goal": "...",
   "check_cmd": "pytest -q && ! grep -rn -e --legacy app"},
  {"title": "Release: changelog", "covers": ["R4", "R5", "R6"], "files": ["CHANGELOG.md"], "depends": ["1", "2", "3"],
   "goal": "...", "check_cmd": "grep -q to_csv CHANGELOG.md"}]}
```

- **Read first:** `references/build-plan.md` for more than five asks; `references/research-plan.md` and `references/research-items.md` for research or a read-only item; `references/planning.md` for a survey, a check for work that is not code, or shared files.
- **Too large to read:** list and size it with a command (`ls`, `wc`, `head` of a few files), never read it to plan. Item 1 is a survey with `"extend_plan": true`: after it the script has you plan the rest.
- **`files`**: every file the item may change. Each such item has a **`check_cmd`**: the repository's own tests, narrowed to the item, and a search where no test would fail (item 3). The top-level `check_cmd` checks the whole task.
- **`questions`**: only what neither the request nor the workspace answers and whose answer changes the result, each with the `default` you would act on. A fact the result must hold that no file gives is a question: never leave it out or make it up. Before you write one, read `references/questions.md`.

Then write the request verbatim to a file beside the plan, with your file-writing tool, and run `ad start --root <the repository or folder the request names; file paths start there> --statement-file <that file> --plan <file>`. Add `--mode main_session` when you will do the items yourself. If you are not sure, or the user asks you to delegate or for parallel work, first read *Who does the work* in `references/run-commands.md`.

## 2. Run

`start` prints the first action, and `ad next --task <T>` prints each one after it. Do what each action's `next` says, until the action is `report`. Three commands are yours to run unprompted: `ad plan`, `ad decide`, `ad annotate`.

Read `references/run-commands.md` when the work changes, when you make a real choice between options, or when an item not yet finished needs new direction.

## 3. Report

When the action is `report`, read `references/report.md` and write that report.

## Never

- Edit, commit or revert workspace files yourself, except as an executor following a brief (`do_yourself`).
- Clear a stop without the user's reply, or approve a step for them.
- End your turn while an executor is still working.
- Edit `state.json` or `record.jsonl` by hand.
