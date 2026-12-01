# Report

When the action is `report`, the output is the summary: `ad finish --task <T>` prints it again. Write:

1. A first sentence answering the plan's `question`.
2. The supporting points, grouped by requirement.
3. Each decision: the chosen option, and each rejected option with why it lost.
4. Each item whose `skill` in the summary is not null, with that skill's name. Leave this point out when every `skill` is null: this method is not a skill an item used.
5. Last, each of these that is not empty:
   - failed items and why;
   - review gaps. When `review_state` is `missing`, say that the work was to be reviewed and no review was written, so it is not reviewed;
   - `changed_answers` and the items they affect;
   - `untracked_left`: new files the task left that no commit holds. A name that starts with `../` is outside the task's root, elsewhere in the repository;
   - `outside_patches`: changes an executor made to files of no item. They did not land and are saved in these patch files. Their paths start at the top of the git repository, so `git apply` reuses one only when it is run there: from a folder below it, git skips the files outside that folder without an error;
   - `kept_files`: new files a run made that belong to no item and could not be put in the main folder, each with `why` (another file of that name is there, or the copy failed). The run's file is saved at `kept`; when `kept` is null it is lost;
   - `branches_left`: branches that hold an attempt that clashed and was redone. The user may delete them;
   - the cost;
   - each `checks_changed` entry: a check that was changed, or whose item was dropped, after it had failed. Say what the check was, what it is now and the user's answer that allowed it, word for word;
   - each `unconfirmed_defaults` entry: say that the work acted on this default and that the user has not confirmed it;
   - every other assumption the result rests on that the request did not state and the user did not confirm, whether or not it was one of the plan's questions: the period, the currency or unit, which source or file you took, how you read an unclear word. One line each, named as an assumption.

In a git repository, say which branch the commits are on (`start` printed it as `commits`) and that nothing was pushed. The user should already know the branch: the `next` of `start` has you name it in your first message after `start`, before any item is committed.

When the task stopped instead (the action is `stop`), there is no report yet. Say what is finished and on which branch, which items did not start or finish and why (the stop's `detail`), and what the user has to do.

When the user accepts, run `ad mark --mark accepted --task <T>`. For rework, run `ad mark --mark reworked --reason "<reason>" --task <T>` and do its `next`. If the user says neither, run `ad mark --mark unmarked --task <T>`. When nobody can reply (an unattended run), do not ask for a mark and do not run `mark`: `references/unattended.md`.
