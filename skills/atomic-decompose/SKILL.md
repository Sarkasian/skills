---
name: atomic-decompose
description: "Splits a large request into small checked work items, asks its open questions once and runs them from saved state. Use when a request names several deliverables or files, says every, all or whole, or asks to figure out, investigate, compare, plan, migrate, audit or clean up; or to resume .atomic-decompose/. Not for one edit, fix, fact, command, explanation or summary, or a change in one file."
license: MIT
metadata:
  version: 0.6.0
---
# Atomic Decompose

You plan and ask; the script runs the work. `ad` is `python3 <dir>/scripts/decompose.py` (`<dir>` holds this file and `scripts/decompose.py`), and `<T>` is the task folder `start` prints. Every command prints JSON with a `next` field: do what it says. On `ERROR [code]`, do its `next:` line; if that is not enough, read that code's section in `references/recovery.md`. `ad --help` lists every command.

**Nobody to answer** (the request says the run is unattended or non-interactive, or you cannot ask the user): read `references/unattended.md` before `start`.

## Continuing a task

After compaction, or in a new session with a folder under `<workspace>/.atomic-decompose/`, run `ad status --task <T>` and do its `next`. With several folders, take the newest `updated_at` in `state.json`. Never ask the user again what `status` shows as answered. If the user says this method should not have engaged, run `ad log wrong_engagement --task <T>`.

## 1. Plan

Read only what the plan needs. Then write a plan file, in a temp folder outside the workspace:

```json
{"question": "Are slugify and truncate added to textutils.py, tested and listed in README.md?",
 "requirements": ["slugify(text)", "truncate(text, width)"],
 "questions": [{"type": "scope", "text": "Does truncate's width count the '…' it adds?", "default": "Yes"}],
 "check_cmd": "python3 -m unittest -q",
 "items": [
  {"title": "Add slugify", "covers": ["R1"], "files": ["textutils.py", "test_textutils.py", "README.md"],
   "goal": "Add slugify(text) after normalize_space: lowercase, runs of non-alphanumerics become one '-', no leading or trailing '-'. Test class Slugify: 'Hello, World!' -> 'hello-world', '' -> '', '--a--' -> 'a'. README: one line under Functions.",
   "check_cmd": "python3 -m unittest -q test_textutils.Slugify"},
  {"title": "Add truncate", "covers": ["R2"], "files": ["textutils.py", "test_textutils.py", "README.md"],
   "goal": "...", "check_cmd": "python3 -m unittest -q test_textutils.Truncate", "needs": ["Q1"]}]}
```

- **`requirements`**: each part of the request, numbered R1, R2 and so on. Every one needs an item that `covers` it.
- **One item, one deliverable.** Its `goal` is all the executor gets, so look the facts up and write them in: names, places in the file, the exact behaviour, the edge cases.
- **`files`**: every file the item may change (`dir/` covers a folder). Items that share a file run in order in one executor; items that share none run at the same time, each without the others' changes. So give separable parts separate files, but do not force a split: the script decides what runs at once, even when the user asks for parallel work. Items that change the same symbol, or where one's check needs another's change (a rename and its callers and tests), are one item or chained with `depends`. `depends: ["<id>"]` makes an item wait for another's result (its `id`, or its position from 1).
- **`check_cmd`**, on every item with `files`: the repository's own test command as one string, narrowed to the item where possible. It must fail while the work is missing or wrong; where no test would (a rename, a removal, docs), add a search: `python3 -m unittest -q && ! grep -rn old_name src README.md`. The top-level `check_cmd` checks the whole task.
- **A read-only item** (research, a comparison) has no `files`. Give it `check`: the points you will judge its result by. For a research item, read `references/research-items.md`.
- **`questions`**: only what neither the request nor the workspace answers and whose answer changes the result, each with the `default` you would act on. A fact the result must hold that no file gives (an owner, a contact, a date) is a question: never leave it out or make it up. Before you write one, read `references/questions.md`: the types (`scope`, `user_only`, `confirm`), when a request has none, and what no question may offer. `approval` is a step that deletes something or cannot be undone, and only the user's reply answers it. Put each question's id in the `needs` of the items it changes.
- **`skill`**: the name of an installed skill that fits the item, if one does.

Then run `ad start --root <the repository or folder the request names; file paths start there> --statement "<the request verbatim>" --plan <file>`. Add `--mode delegate` only when the user asks you to delegate the work, `--mode main_session` when you have no tool that starts another agent on a prompt and returns its reply, and `--max-parallel <N>` when the user says how many may work at once.

## 2. Run

`start` prints the first action, and `ad next --task <T>` prints each one after it. Do what each action's `next` says, until the action is `report`. Three commands are yours to run unprompted.

Read `references/run-commands.md` for them: `ad plan` when the work changes (a discovery, or the user rescopes), `ad decide` when you make a real choice between options, `ad annotate` when an item not yet finished needs new direction.

## 3. Report

When the action is `report`, read `references/report.md` and write the report it describes. It also says what to run when the user accepts the report or asks for rework.

## Never

- Edit, commit or revert workspace files yourself, except as an executor following a brief (`do_yourself`).
- Clear a stop without the user's reply, or approve a step for them.
- End your turn while an executor is still working.
- Quote check output in the report except from a fresh run.
- Edit `state.json` or `record.jsonl` by hand.
