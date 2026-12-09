# Commands you run unprompted

Read this during a run when the work changes, when you make a real choice between options, or when an item that is not finished needs new direction. Read its last section, *Who does the work*, before `start` when the user asks you to delegate or asks for parallel work, and whenever you are not sure who is to edit the files. `<T>` is the task folder, as in SKILL.md.

- **The work changes** (a discovery, or the user rescopes): edit `<T>/plan.json`, then run `ad plan --task <T>`. It adds new items and edits items that have not started. To drop one, give it `"status": "dropped"`. To end one that the user said to leave undone, give it `"status": "failed"` and `"failure": "<the user's words>"`. A check that has failed is changed, and its item dropped, only after the user answered a question about it (`check_locked` in `references/recovery.md`). When the user asks for something new that the task's requirements do not cover, read `references/continuing.md`.
- **The action `extend_plan`** (an item with `"extend_plan": true` is done): no item starts until you have read its result, edited `<T>/plan.json` and run `ad plan --task <T>`. The `next:` line says how. `ad plan --task <T> --stands` says the plan stands as it is. The warnings of `start` are printed again.
- **The action `extend_plan` with `found`** (an executor ran `done --found "<fact>"` on any item: it met something the plan did not know): the same stop, after any item. Read `found`, change the items still to come or add one, then `ad plan --task <T>`; or `ad plan --task <T> --stands`. When you do an item yourself and meet such a fact, pass `--found` too: the plan in the file, not your memory, is what the next session reads.
- **The review** (the action `finish` with `review`): add an item only for a finding that leaves a requirement unmet or a result wrong, one item for all such findings on one finished item's files, titled `Fix <that item's title>`. Wording, format and style are gaps you name in the report.
- **A real choice between options**: `ad decide --question "<choice>" --chosen "<option>" --reject "<option>::<why it lost>" --criteria <Q-ids> --task <T>`, with `--because "<evidence>"` when no question holds the criteria.
- **New direction for an item not yet finished**: `ad annotate --item <id> --note "<direction>" --task <T>`. Its next brief carries the note. A running item reads it only on a retry.

## Who does the work

Set this at `ad start`. One side edits the files of a brief, never both.

- **You do the items yourself: `--mode main_session`.** Use it when you have no tool that starts another agent on a prompt and returns its reply, and when you have such a tool but mean to do the work in this session. Every action is then `do_yourself`: one brief at a time, in the workspace itself, and `next` after the brief's last `done`.
- **Without it** the script may print `dispatch`: each brief goes to an executor, which works in a folder of its own (a git worktree) and replies when it is finished. Wait for every reply, then run `next`: that puts their commits in the workspace.
  - Never edit the main workspace outside a brief. What you change there while a run is out is in the way when the run lands (`land_blocked`).
  - Never start an executor in the background and then also do the items yourself. Two writers of one brief end as two versions of the same files.
  - If you find you cannot start an executor after all, do each brief yourself, one after the other, in the folder the brief names, and run `next` after the last `done`.
  - If it happened anyway, nothing is lost: the stop `land_blocked` says where each side's work is and how to keep both (`references/recovery.md`).
  - `in_place` in the output: the root holds uncommitted files that no item owns, and a copy would not hold them. The items that write then run one after the other in the main folder; nothing for you to do.
- **`--mode delegate`** only when the user asks you to delegate the work.
- **The user asks for parallel work:** do not force a split for it. The script decides what runs at once, even when the user asks for parallel work: items that share no file run at the same time, items that share one run in order.
- **`--max-parallel <N>`** when the user says how many may work at once.
- `--statement "<the request verbatim>"` still works in place of `--statement-file`. Use it only for a request with no quotes, back-quotes or `$` in it: the shell changes those before the script sees them.

## Warnings from start and plan

`start` and `plan` may print `warnings`. They refuse nothing, and each is printed once. Each names what to change: an item that covers more than 3 requirements or lists more than 5 files ("split it: one deliverable per item"); a path, a back-quoted name or a number of the request that no requirement, goal or `files` has; a request that says to leave something alone, or to be told something, with no requirement for it. When a warning is right, fix `<T>/plan.json` and run `ad plan --task <T>` before the first item is worked on. When it is wrong, carry on.

A path the user said to leave alone can also go in the plan's top-level `protect` list (`"protect": ["config/", "LICENSE"]`): no item may list it, and `done` refuses a change to it.
