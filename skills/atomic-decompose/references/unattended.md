# Unattended runs

Read this before `start` when nobody can answer during the run: the request says so (unattended, non-interactive, headless, "do not ask me questions"), or you have no way to put a question to the user and wait for the reply.

Add `--unattended` to `ad start`. It tells the script that nobody can reply; the script also takes that from an answer recorded with `--source default_unconfirmed`. It changes two things: how a failed task check ends the run, and what happens to an item that cannot be verified (both below).

Every rule of SKILL.md still holds. Silence is not a reply. A request that says "do not ask me, state your assumptions and carry on" lets you act on your own defaults for the plan's questions. It does not let you do the user's part of a stop: make their commit, stash or undo their changes, approve a step, or run `resume`.

## The plan's questions (the action is `ask`)

Do not ask. Run `ad answer --defaults --source default_unconfirmed --task <T>`, then `ad next --task <T>`. Each default is recorded as not confirmed by the user, and the summary lists it in `unconfirmed_defaults`.

- Never run `ad answer --defaults` without `--source default_unconfirmed` here: it records that the user accepted the defaults.
- `open_questions` from `next` means the round is not recorded yet: run the `answer` command above, then `next` again.
- A question with no default stays open, and `next` answers `open_questions` again. Treat that as a stop, below.
- **An `approval` question is never answered by a default.** `answer --defaults --source default_unconfirmed` leaves it open (`left_open`), and `next` goes ahead with the items that do not need it. The item that deletes, or does what cannot be undone, is not started. When the rest is finished the task stops for the question: that is a stop, below. So when you write the plan for an unattended run, give every step that deletes files or data, or that cannot be undone, an `approval` question, and put its id in the `needs` of the item that does the step. A destructive step with no `approval` question is not held back by the script: nobody has agreed to it, so leave it out of the plan and say so in your last message.

## A stop, or an error that says `resolves: needs_user`

This covers the action `stop` (`needs_user`, `land_blocked`, `task_checks_failed`), and every error whose second line is `resolves: needs_user`, such as `no_commit`, `dirty_files`, `uncommitted_changes` and `task_stopped`. It also covers the stop for items held back: an open `approval` question, or a file with the user's uncommitted changes (`start` lists those items in `held` and goes ahead with the others; do those first). The script does not let a default clear a stop: on a stopped task it refuses `answer --defaults --source default_unconfirmed` (`task_stopped`).

Do not do what the message asks the user to do, and do not work round it by doing the request without this method. End your turn with a message that says:

1. what is finished, and on which branch its commits are;
2. what stopped the run: the code and its message;
3. what the user has to do, with the command when the message names one;
4. how to go on afterwards: the `start` command to rerun, or `ad answer` and `ad resume` with the task folder.

The task folder keeps the state, so a later session continues from it with `ad status --task <T>`.

## An item that cannot be verified keeps its work

With a user to ask, an item that asks a question (`block --question`), asks for an approval (`block --approval`) or fails its check three times is put aside: its diff goes to a patch and its files go back, until the user replies. With nobody to reply that would take finished work out of the workspace for good. So in an unattended run:

- The item's own files stay as the executor left them and are committed, with `NOT VERIFIED: <why>` in the commit message. The item is recorded as done but not verified: `status` and the summary show it as `unverified`, with `kind` (`question`, `approval` or `check`) and `why`. `block` prints `"status": "unverified"`, and the third failed `done` prints `ERROR [item_unverified]`: go on to the next item, and do not undo the work.
- A change to a tracked file that no other item owns is the item's work too: it is committed with it and shown as `also_changed`.
- A change the item may not make is not committed, because nobody agreed to it: a deleted file outside the item, a path the plan protects, a file outside the task's root. In a run that works in place it stays in the workspace and the item lists it in `uncommitted`; from a worktree it goes to the run's patch in `outside_patches`.
- A change to a file of an item that has not started stays in the workspace for that item. It does not hold that item back as an uncommitted change: the item's brief names it, and the item commits it with its own work.
- The other items carry on. An item that depends on it runs on its work and is judged by its own check alone.
- A question the item asked stays on record, open.
- The run goes on to the action `report`, and the task ends with the status `unverified`, not `complete`. The report says so near the top (`references/report.md`). With such an item, a task check that fails makes no fix item: the summary carries it as `task_check` and the report says that it FAILED.
- This does not apply to an item that changed nothing, to a read-only item or to a fix item for the task check: those wait or fail as before, and the run ends at the stop.

In a later session with the user, show them the unverified items. `ad mark --mark accepted` records that they take the work as it is; `ad mark --mark reworked --reason "<reason>"` reopens the task for an item that redoes or checks it.

## A task check that fails (the stop `task_checks_failed`)

The run never ends waiting on a question about a task check. It ends by itself, stopped, and the stop is the result:

- A task check that did not run at all (the command was not found, the shell could not parse it, the code of its `python -c` does not compile) gets no fix item: no item makes it run, and nobody is there to allow another check. The run stops at once.
- A task check that ran and that the work fails gets a fix item, as in any run. When that item's executor asks a question about the check (`block --question`), the run stops as `task_checks_failed`, not as `needs_user`.

The stop then carries `task_check` (`kind`: `broken`, the check did not run, so it says nothing about the work; or `fails`, it ran and the work does not pass it; with `why`, `command`, `exit_code`, `log` and the `output` tail) and `done`, the finished items with their commits. Its `next` says what your last message holds. Write it as the result, not as a question: the task check FAILED, which of the two kinds, its command and output; the finished items and their commits; what an executor says about the check, as its claim and not as settled; that the task is not marked. Do not change the check or the work to make it pass: `plan` refuses a changed check (`check_locked`) until the user has answered a question about it. A later session with the user goes on with `ad answer` and `ad resume`.

`start` and `plan` refuse a plan whose check cannot be parsed (`plan_invalid`), before any item runs: fix the command and rerun. This is tested on POSIX only, by `sh -n` and by compiling the code of a `python -c`; nothing of the check runs.

## The report (the action is `report`)

Write the report as `references/report.md` says. Name each `unconfirmed_defaults` entry and say that nobody confirmed it. Name every other assumption the result rests on in the same list, whether or not it was one of the plan's questions: a period, a currency or unit, a source you chose, a reading of an unclear word. Do not ask the user to accept or rework, and do not run `ad mark`: say that the task is not marked.
