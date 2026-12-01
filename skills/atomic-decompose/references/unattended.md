# Unattended runs

Read this before `start` when nobody can answer during the run: the request says so (unattended, non-interactive, headless, "do not ask me questions"), or you have no way to put a question to the user and wait for the reply.

Every rule of SKILL.md still holds. Silence is not a reply. A request that says "do not ask me, state your assumptions and carry on" lets you act on your own defaults for the plan's questions. It does not let you do the user's part of a stop: make their commit, stash or undo their changes, approve a step, or run `resume`.

## The plan's questions (the action is `ask`)

Do not ask. Run `ad answer --defaults --source default_unconfirmed --task <T>`, then `ad next --task <T>`. Each default is recorded as not confirmed by the user, and the summary lists it in `unconfirmed_defaults`.

- Never run `ad answer --defaults` without `--source default_unconfirmed` here: it records that the user accepted the defaults.
- `open_questions` from `next` means the round is not recorded yet: run the `answer` command above, then `next` again.
- A question with no default stays open, and `next` answers `open_questions` again. Treat that as a stop, below.

## A stop, or an error that says `resolves: needs_user`

This covers the action `stop` (`needs_user`, `land_blocked`, `task_checks_failed`), and every error whose second line is `resolves: needs_user`, such as `no_commit`, `dirty_files`, `uncommitted_changes` and `task_stopped`. The script does not let a default clear a stop: on a stopped task it refuses `answer --defaults --source default_unconfirmed` (`task_stopped`).

Do not do what the message asks the user to do, and do not work round it by doing the request without this method. End your turn with a message that says:

1. what is finished, and on which branch its commits are;
2. what stopped the run: the code and its message;
3. what the user has to do, with the command when the message names one;
4. how to go on afterwards: the `start` command to rerun, or `ad answer` and `ad resume` with the task folder.

The task folder keeps the state, so a later session continues from it with `ad status --task <T>`.

## The report (the action is `report`)

Write the report as `references/report.md` says. Name each `unconfirmed_defaults` entry and say that nobody confirmed it. Do not ask the user to accept or rework, and do not run `ad mark`: say that the task is not marked.
