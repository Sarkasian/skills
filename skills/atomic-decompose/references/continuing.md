# Continuing in a workspace that has a saved task

Read this when `<workspace>/.atomic-decompose/` holds several task folders, or when the user's message asks for something the saved task does not cover. `<T>` is a task folder, as in SKILL.md.

## Several folders

Take the folder with the newest `updated_at` in its `state.json`, and run `ad status --task <T>` on it.

## A request the saved task does not cover

`ad status --task <T>` lists the task's requirements and its items. Compare the user's message with them.

- **The message is covered** (it asks to go on, or asks about the result): do the `next` of `status`.
- **The message asks for something else.** The saved result answers the old request only. Never reply that the task is complete, and never do the finished items again. The new request is planned like any other, as requirements with items that cover them:
  - **It continues the same job** (the same files, more of the same kind of work, a part that was left out): edit `<T>/plan.json`. Keep what is there. Add each new part to `requirements`, and add the items that cover them, each with its `goal`, `files` and `check_cmd` as SKILL.md says. Then run `ad plan --request "<the new request verbatim>" --task <T>`, then `ad next --task <T>`. `plan --request` reopens a task that had ended; without `--request` a task that has ended refuses `plan` (`task_complete`). When the task is stopped, clear the stop first, as its `status` says.
  - **It is another job:** write a new plan file and run `ad start`, as SKILL.md says. The old task folder stays as it is.
  - Either way, write the new items for what is missing, not for what the earlier items delivered: `status` shows each finished item with its commit. Each brief then names, under "Already finished in this workspace", the done items of the other tasks here and of this task before the request, so no executor does them twice.
- **The user wants the finished result changed** (rework): `ad mark --mark reworked --reason "<reason>" --task <T>`, then its `next`.

Files in a `.atomic-decompose/` folder (plans, patches, logs, worktrees) are this method's own. `start` and `plan` never count them as uncommitted changes, so they hold no item back. A file with a change of the user's still does: `references/recovery.md`, *Items held back*.
