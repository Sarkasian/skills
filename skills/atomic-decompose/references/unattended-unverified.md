# Unattended runs: an item that is not verified

Read this when nobody can reply and `block` prints `"status": "unverified"`, or `done` prints `ERROR [item_unverified]`.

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
