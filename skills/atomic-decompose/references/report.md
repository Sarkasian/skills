# Report

This file also says what to run when the user accepts the report or asks for rework. When the action is `report`, the output is the summary: `ad finish --task <T>` prints it again. Never quote check output in the report except from a fresh run. Write:

1. A first sentence answering the plan's `question`. When the summary has `unverified`, the answer is not a plain yes: the task is not complete (its `status` is `unverified`).
2. Only when the summary has `unverified`, straight after that sentence: each item in it, by id and title, with why it is not verified (`why`) and where its work is. The work is in the workspace: in the commit `commit` names, and a file listed in `uncommitted` is changed there and not committed. `kind` says what happened: `question`, the item asked the user and nobody could reply (a check it says is wrong, or a fact it needs); `approval`, a step of it has nobody's approval; `check`, its check still failed on the last try. Say that these items are done but not verified, never that they passed. When the summary has `task_check`, say here too that the task check FAILED, with its command, its `kind` (`broken`: it did not run; `fails`: the work does not pass it) and its `output`. An item that depends on an unverified item and passed its own check is verified; do not call it unverified.
3. The supporting points, grouped by requirement.
4. Each decision: the chosen option, and each rejected option with why it lost.
5. Each item whose `skill` in the summary is not null, with that skill's name. Leave this point out when every `skill` is null: this method is not a skill an item used.
6. Last, each of these that is not empty:
   - failed items and why;
   - review gaps. When `review_state` is `missing`, say that the work was to be reviewed and no review was written, so it is not reviewed;
   - `changed_answers` and the items they affect;
   - `untracked_left`: new files the task left that no commit holds. A name that starts with `../` is outside the task's root, elsewhere in the repository;
   - `outside_patches`: changes an executor made to files of no item. They did not land and are saved in these patch files. Their paths start at the top of the git repository, so `git apply` reuses one only when it is run there: from a folder below it, git skips the files outside that folder without an error;
   - `kept_files`: new files a run made that belong to no item and could not be put in the main folder, each with `why` (another file of that name is there, or the copy failed). The run's file is saved at `kept`; when `kept` is null it is lost;
   - `branches_left`: branches that hold an attempt that clashed and was redone. The user may delete them;
   - the cost;
   - each `checks_changed` entry: a check that was changed, or whose item was dropped, after it had failed. Say what the check was, what it is now and the user's answer that allowed it, word for word;
   - each `unconfirmed_defaults` entry: say that the work acted on this default and that the user has not confirmed it. An entry with `guess` is a value recorded for a `user_only` question that the user never gave: name the value (`answer`) and say that it is a guess;
   - each item's `also_changed`: files the item changed that were in no item's `files`. They are in the item's commit. One line per item: "also changed: <files>";
   - every other assumption the result rests on that the request did not state and the user did not confirm, whether or not it was one of the plan's questions: the period, the currency or unit, which source or file you took, how you read an unclear word. One line each, named as an assumption.

In a git repository, say which branch the commits are on (`start` printed it as `commits`) and that nothing was pushed. The user should already know the branch: the `next` of `start` has you name it in your first message after `start`, before any item is committed.

When the task stopped instead (the action is `stop`), there is no report yet. Say what is finished and on which branch, which items did not start or finish and why (the stop's `detail`), and what the user has to do.

A task that ended `unverified` is marked like a complete one: accepted when the user takes the unverified items as they are. Nothing later turns such an item into a verified one; for rework, plan an item that redoes or checks its work.

When the user accepts, run `ad mark --mark accepted --task <T>`. For rework, run `ad mark --mark reworked --reason "<reason>" --task <T>` and do its `next`. If the user says neither, run `ad mark --mark unmarked --task <T>`.

## With nobody to reply (an unattended run)

The rules of such a run are in `references/unattended.md`.

Write the report as above. Name each `unconfirmed_defaults` entry and say that nobody confirmed it. Name every other assumption the result rests on in the same list, whether or not it was one of the plan's questions: a period, a currency or unit, a source you chose, a reading of an unclear word. Do not ask the user to accept or rework, and do not run `ad mark`: say that the task is not marked.
