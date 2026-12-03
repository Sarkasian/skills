# Recovery

Read the section for the error code you got. `ad --help` lists every command. Each section says who acts and what to run. One rule holds in all of them: never undo, revert or delete a change you did not make. Ask the user.

When nobody can reply (an unattended run), an error that says `resolves: needs_user` and every stop end the run: do not do the user's step yourself. `references/unattended.md` has the rules of such a run, `references/unattended-stop.md` says what to report, and `references/unattended-questions.md` what `open_questions` allows first.

## check_failed, item_failed, item_unverified

These go to the executor. Read the log tail in the message and fix the work, then run `done` again.

**When the check itself is wrong, do not make it pass.** A check is wrong when it contradicts the item's goal or the request, when it expects a wrong value (a golden file that holds 2.6 where the right mean is 2.5), or when it can pass only if you special-case a value, break code that is right, weaken another test or change a file the request says to leave alone. Special-casing the code so that such a check passes is a wrong result marked done. Park the item with `block <id> --question "the check <cmd> is wrong: <why>"` and go on to your next item: the question stops the task for the user (`needs_user`), as under `check_broken` below. The same holds for a fix item that the task checks made: its goal says so.

**check_locked:** a check that ran and failed is not swapped for one that passes. Once an item's check has failed, `plan` refuses to change that item's `check_cmd` or to drop the item, and it refuses to change the task's `check_cmd` while such an item is open or after a task check failed. It allows it only when the user has answered a question that an executor asked with `block` (for an item: a question of that item), and then the change goes on record as `check_changed` and into the summary's `checks_changed`, which the report must name. A default answers no such question, so an unattended run cannot change a failed check.

After the user's answer, do what the answer says and nothing more:

- It says the check is wrong and what to run instead: fix `check_cmd` in `plan.json`, run `plan`, then `next`.
- It says to leave the check failing (the fault is in a file that is not yours to change): do not change the check. Give the item `"status": "failed"` and `"failure": "<the user's words>"` in `plan.json`, run `plan`, then `next`. The item ends failed with that reason; if the task check then fails too, the task stops with `task_checks_failed` and names the item. Report the failing check; never say the checks pass.
- It decides nothing ("no preference", "use your judgement"): that allows neither a changed check nor code changed to make the check pass. Leave the check failing, as in the point above, and say in the report that the user gave no decision.

Otherwise: A long log is cut to its last lines and characters, and the message names the whole log file. After 3 failed tries the item fails, and work that depends on it fails too. Go on to your next item.

- **In a git repository** the item's files go back to the last commit, and its last diff is saved under `<T>/patches/` (`git apply` gives it back). The message then says `its files are back as they were`.
- **Without git**, or when the diff could not be saved, nothing is restored. The message says `its files are left as they are`, and the failed attempt is still in them.

**item_unverified:** only in a run with nobody to reply (`references/unattended-unverified.md`). The check failed on the third try, and the item's work is not taken away: it is committed and the item is recorded as done but not verified. Do not undo it and do not try again; go on to the item the `next:` line names. In such a run `block` keeps an item's work in the same way and prints `"status": "unverified"`.

The coordinator names failed items in the report, or retries one by editing it in `plan.json` and giving it `"status": "pending"`, then running `plan` and `next`.

## check_broken

The check command itself could not run: the command was not found, the module is missing, the shell could not parse it, or the code of its `python -c` does not compile. It does not use up a try. If the command is wrong, the executor parks the item with `block <id> --question "the check <cmd> is wrong: <why>"`. That question stops the task (`needs_user`) like any other, and `plan` is refused while it is stopped. So the coordinator tells the user that the check is wrong and what it will run instead, records the reply with `answer`, and runs `resume`. Only then does it fix `check_cmd` in `plan.json` and run `plan`, then `next`: the item reruns with the new check. The `next` of `resume` says the same: after an answer to an item's question it names `plan` before `next`, because `next` starts the item again as it is and `plan` does not edit a running item.

## outside_files, no_changes, no_result, not_running, out_of_order

These go to the executor.

- **outside_files:** a changed file that no other open item owns is not refused: `done` adds it to the item, commits it and prints it as `also_changed`, so no approval is needed for it, and `block` for such a file alone puts nothing aside (it answers `"blocked": false` and says to run `done`). A change to a file of a later item of the same brief is left for that item. What `done` refuses is named with its reason: a file of another item, a path in the plan's `protect` list, a deleted file, or a name that starts with `../`, a file of the repository outside the task's root, which no item can change. For each, do the first of these that fits: the change belongs to the other item's goal, so undo it here and leave it to that item; the goal does not need it, so undo your change; only when the goal cannot be met without it, ask with `block <id> --question "item <id> needs <file>: <why>"`, or `block <id> --approval "<step>"` for a deletion or a step that cannot be undone. If you did not change one of the files named, do not revert it: reply `files changed that I did not change` and stop.
- **no_changes:** do the goal. If the item truly needs no change, run `done <id> --no-change "<why>"`.
- **no_result:** a read-only item has no result file. Write the result to the path the message names, then run `done` again.
- **not_running:** the item is finished, failed or blocked, so it is not yours to finish. Go on to the item the `next:` line names.
- **out_of_order:** a brief's items are done in order by one executor. Do the item the message names first.

## Refused by start or plan

- **plan_invalid:** the message lists every problem in the plan file at once, each with its place in the file (`items[1].goal`, `questions[0].type`, `requirements[2]`; positions count from 0). An unknown field is named with the field that was meant (`items[0].file: unknown field; write `files``). Fix them all and rerun the same command. A file that is not JSON gives one problem, with its line and column: write the file again with your file-writing tool, not through the shell.
- **task_exists:** the workspace has a saved task, and `start` made nothing. The message shows each saved task and the command that extends it; `--separate` starts a second task. `references/continuing.md` says which is right.
- **bad_input** for `--statement` or `--request`: give the text one way, as the words or as a file (`--statement-file`, `--request-file`), and a file that exists. `"status": "dropped"` works only on an item that is pending, failed or blocked; `check_timeout_s` is a whole number of seconds, 1 or more. A `check_cmd` that "can never pass" could not be parsed (a shell syntax error, or the code of a `python -c` that does not compile; tested without running it, on POSIX only): write it so that it parses, with longer code in a script file.
- **plan_unreadable:** the plan file is not there or cannot be read. Give the right path.
- **files_not_found:** none of the planned files is under `--root`, and nothing else the plan names (a `protect` path, a path in a goal or a check) is there either. Give `--root` the folder the request changes. If every file really is new and the root is right, rerun the command the error prints: it is yours with `--new-files` added.
- **nested_repo:** a planned file is in a git repository below the root. Rerun `start` with the `--root` the message names.
- **no_commit:** the git repository has no commit, so there is nothing to restore a failed item to. Ask the user to make a first commit, then rerun `start`. Do not make that commit yourself: what goes into the repository's first commit is the user's choice.
- **ignored_files:** git ignores a planned file (`.gitignore`), so `done` could never see the item's change or commit it. Take the file out of the item's `files`: build output is made by a check, not committed by an item. If the file really is the item's work, ask the user to stop ignoring it. Then rerun the command.
- **dirty_files:** only `plan` refuses with this. A file the plan gives to an item has uncommitted changes, or is a new file git does not track. An item would commit those changes as its own, or lose them when it fails. Ask the user to commit, stash or undo them, then rerun the command. `plan` does not refuse the half-made work of an item that is still open. `start` does not refuse: see *Items held back* below.
- **task_complete:** the task has ended (`complete`, or `unverified`), so `plan`, `resume` and `stop` are refused. The user's rework reopens it: `mark --mark reworked --reason "<reason>"`. So does a new request from the user that continues the same job: add its requirements and items to `plan.json` and run `plan --request "<the request verbatim>"` (`references/continuing.md`).
- **bad_input:** a flag or value is wrong. The `next:` line is the `--help` command to run.

## Items held back: uncommitted changes, and approval questions

Two things keep an item from starting while the rest of the task goes ahead. When nothing else can run, the task stops (`needs_user`) and the stop's `detail` names each one.

- **A file of the item has uncommitted changes that are not this task's work** (`start` lists these items in `held`; the stop says `item <id> is not started: <files> has uncommitted changes`). The item would commit the user's change as its own, or lose it on a failure. Tell the user at once which items wait and why. Never commit, stash, undo or copy away those changes yourself, and do not do the item's work another way. After the user has committed, stashed or undone them, run `resume`, then `next`: the item starts. While the change is still there, `next` stops again. This counts every tracked file with a change, and a new untracked file only when it was there at `start`. A file in a state folder of this method (`.atomic-decompose/`, wherever an earlier task left one) never counts.
- **An `approval` question is open** (the stop says `Q<n> (approval: only the user's reply answers it)`). Record the user's reply with `answer --id <Q> --text "<reply>"`, then `resume` and `next`.
- **approval_needed:** you tried to answer an `approval` question with `--source default_unconfirmed`. Leave it open and run `next`.

## Stops: needs_user, land_blocked, task_checks_failed

- **needs_user:** questions from executors, approvals, and the items held back above. Ask the user all of them in one message, record the answers (`answer --id <Q> --source user --text "<the user's words>"`), then `resume` (with `--approve` or `--deny` for approvals).
  - When the user says to keep the work of an item that was put aside as it is (a check they will not change now, a question that can wait), run `resume --keep <id>`: the item's saved diff goes back into its files and is committed with `NOT VERIFIED` in the message, the item is done but not verified, and the items that depend on it run. The task then ends `unverified`. Only the user's word allows this. **keep_failed:** the diff no longer applies, or the item has none; the message says where the patch is.
- **land_blocked:** git will not put a finished run's commits on HEAD, because of staged or uncommitted changes in the main folder. Nothing is lost: the run's commits are on the branch the stop names, and the main folder is as it was. Changes of the user's: tell the user what git named; once they commit, unstage or stash it, run `resume`, then `next`. Changes you made yourself in the main folder while executors worked: `git stash push -- <those files>`, then `resume` and `next` (the run lands), then `git stash pop`, which puts yours back on top; where both changed the same lines, git marks a conflict to settle by hand. Never `git checkout`, `reset` or delete either side.
- A run whose commits clash with work that landed meanwhile does not stop: its items go back to be redone on the current files. The earlier attempt stays on the branch the note names, and the summary lists that branch in `branches_left` for the user to delete.
- The task-wide checks run when no item is left to do, not after each round: a check that looks for what a later item writes would fail until then. A failure adds a fix item.
- **task_checks_failed:** the task-wide checks still fail after 2 automatic fix items, or they fail at `finish` while an item is failed (the detail names the item and why). Show the user the log it names, and ask whether to add a fix item or stop. The stop carries `task_check`: `kind` is `broken` when the check did not run (not found, a syntax error of its own) and `fails` when it ran and the work does not pass it. In an unattended run (`references/unattended-stop.md`) a `broken` task check stops the run at once, and so does a fix item whose executor asks about the check: that stop's `next` says to end the run with the result, without a question.

## uncommitted_changes, not_finished, review_needed, checks_failed, not_complete

- **uncommitted_changes:** tracked files changed during the task and no item committed them. Ask the user to commit, stash or undo them, then run `finish`. Do not add an item over them: `plan` refuses that (`dirty_files`).
- **not_finished**, **review_needed:** run `next` and follow it.
- **checks_failed:** a task check fails at `finish` and no item is failed. Add a fix item to `plan.json`, run `plan`, then `next`.
- **not_complete:** `mark` works only after `finish`. Run `finish` first.

## task_stopped, open_questions, handed_back

- **task_stopped**, **open_questions:** the task waits for the user. Do what `next:` says, and only after the user replies. An answer to a `user_only` question on a stopped task needs `--source user`: a value you chose yourself does not clear a stop. `plan --request-file` for a new request of the user's is not refused.
- **handed_back:** `log wrong_engagement` ended this method on the task. Only `status`, `next`, `resume` and `log` still answer; none of them changes the task's work, and `log` still adds its line to the run record. Carry on as normal work.
- When runs were working in git worktrees at that moment, `log wrong_engagement` and `next` print `worktrees_left`: each worktree folder, with a run's unfinished work in it, and its branch. Nothing removes them. Tell the user where they are and that `git worktree remove --force <worktree>` and `git branch -D <branch>` remove them once nothing in them is wanted. Do not remove them yourself.

## state_unreadable, state_write_failed, record_write_failed, task_locked

These are faults (exit 3). Report them, fix the cause (disk, permissions, another running command), then rerun the same command. Never hand-edit the state files.

A lock whose process has died is taken over by itself, except on Windows. There the script cannot ask whether a process is alive without ending it, so it never takes a lock over. Elsewhere a dead lock can still look alive: another process now has its process id, or the file is damaged. So on every system, if `task_locked` comes back and no other command is running, ask the user, then delete `<T>/.lock` and rerun.

## git_failed, git_missing, commit_failed

- **git_failed**, **git_missing:** report them, then `ad stop --condition fault --detail "<cause>"`. After the fix and the user's reply, `resume`.
- **commit_failed:** usually a pre-commit hook. A failing hook is part of the item's work: fix what it names and rerun `done`.
