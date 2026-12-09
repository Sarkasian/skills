# Unattended runs: a stop

Read this when nobody can reply and the action is `stop`, or an error says `resolves: needs_user`.

## A stop, or an error that says `resolves: needs_user`

This covers the action `stop` (`needs_user`, `land_blocked`, `task_checks_failed`), and every error whose second line is `resolves: needs_user`, such as `no_commit`, `dirty_files`, `uncommitted_changes` and `task_stopped`. It also covers the stop for items held back: an open `approval` question, or a file with the user's uncommitted changes (`start` lists those items in `held` and goes ahead with the others; do those first). The script does not let a default clear a stop: on a stopped task it refuses `answer --defaults --source default_unconfirmed` (`task_stopped`).

Do not do what the message asks the user to do, and do not work round it by doing the request without this method. End your turn with a message that says:

1. what is finished, and on which branch its commits are;
2. what stopped the run: the code and its message;
3. what the user has to do, with the command when the message names one;
4. how to go on afterwards: the `start` command to rerun, or `ad answer` and `ad resume` with the task folder.

The task folder keeps the state, so a later session continues from it with `ad status --task <T>`.

## A task check that fails (the stop `task_checks_failed`)

The run never ends waiting on a question about a task check. It ends by itself, stopped, and the stop is the result:

- A task check that did not run at all (the command was not found, the shell could not parse it, the code of its `python -c` does not compile) gets no fix item: no item makes it run, and nobody is there to allow another check. The run stops at once.
- A task check that ran and that the work fails gets a fix item, as in any run. When that item's executor asks a question about the check (`block --question`), the run stops as `task_checks_failed`, not as `needs_user`.

The stop then carries `task_check` (`kind`: `broken`, the check did not run, so it says nothing about the work; or `fails`, it ran and the work does not pass it; with `why`, `command`, `exit_code`, `log` and the `output` tail) and `done`, the finished items with their commits. Its `next` says what your last message holds. Write it as the result, not as a question: the task check FAILED, which of the two kinds, its command and output; the finished items and their commits; what an executor says about the check, as its claim and not as settled; that the task is not marked. Do not change the check or the work to make it pass: `plan` refuses a changed check (`check_locked`) until the user has answered a question about it. A later session with the user goes on with `ad answer` and `ad resume`.

`start` and `plan` refuse a plan whose check cannot be parsed (`plan_invalid`), before any item runs: fix the command and rerun. This is tested on POSIX only, by `sh -n` and by compiling the code of a `python -c`; nothing of the check runs.
