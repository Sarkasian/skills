# Continuing in a workspace that has a saved task

Read this when `<workspace>/.atomic-decompose/` holds several task folders, when the user's message asks for something the saved task does not cover, or when `start` answered `task_exists`. `<T>` is a task folder, as in SKILL.md. Never ask the user again what `status` shows as answered.

## Several folders

Take the folder with the newest `updated_at` in its `state.json`, and run `ad status --task <T>` on it.

## A request the saved task does not cover

`ad status --task <T>` lists the task's requirements and its items, and prints the exact commands: `next` is the one that continues the task, and `new_request` holds the one for a new request. Compare the user's message with the requirements.

- **The message is covered** (it asks to go on, or asks about the result): do the `next` of `status`.
- **The message asks for something else.** The saved result answers the old request only. Never reply that the task is complete, and never do the finished items again. The new request is planned like any other, as requirements with items that cover them:
  - **It continues the same job** (the same files, more of the same kind of work, a part that was left out): edit `<T>/plan.json`. Keep what is there. Add each new part to `requirements`, and add the items that cover them, each with its `goal`, `files` and `check_cmd` as SKILL.md says. Write the new request verbatim to a file with your file-writing tool, then run `ad plan --request-file <that file> --task <T>`, then `ad next --task <T>` (`--request "<the new request verbatim>"` works too, for a request with no quotes, back-quotes or `$`). `plan` with a request reopens a task that had ended or stopped; without one, a task that has ended refuses `plan` (`task_complete`) and a stopped one refuses it too (`task_stopped`). What a stop waited for (a question, an approval, a file with the user's changes) still waits: `next` names it again when nothing else can run.
  - **It is another job** (other files, another goal, nothing the saved task's items would be finished without): write a new plan file and run `ad start`, as SKILL.md says, with `--separate` added. The old task folder stays as it is. Without `--separate`, `start` in a workspace that has a saved task makes nothing: it answers `task_exists`, shows each saved task with its status and prints the command that extends it. That is no fault: it is there so that a request that continues a job is not started as a second task that does finished items again. When in doubt, extend.
  - Either way, write the new items for what is missing, not for what the earlier items delivered: `status` shows each finished item with its commit. Each brief then names, under "Already finished in this workspace", the done items of the other tasks here and of this task before the request, so no executor does them twice.
- **The user wants the finished result changed** (rework): `ad mark --mark reworked --reason "<reason>" --task <T>`, then its `next`.

Files in a `.atomic-decompose/` folder (plans, patches, logs, worktrees) are this method's own. `start` and `plan` never count them as uncommitted changes, so they hold no item back. A file with a change of the user's still does: `references/recovery.md`, *Items held back*.

A task that was handed back (`ad log wrong_engagement`) is no saved task for `start`: it needs no `--separate`.
