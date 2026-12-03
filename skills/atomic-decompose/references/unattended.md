# Unattended runs

Read this before `start` when nobody can answer during the run: the request says so (unattended, non-interactive, headless, "do not ask me questions"), or you have no way to put a question to the user and wait for the reply.

Add `--unattended` to `ad start`. It tells the script that nobody can reply; the script also takes that from an answer recorded with `--source default_unconfirmed`. It changes two things: how a failed task check ends the run, and what happens to an item that cannot be verified (the files named under *During the run* say how).

Every rule of SKILL.md still holds. Silence is not a reply. A request that says "do not ask me, state your assumptions and carry on" lets you act on your own defaults for the plan's questions. It does not let you do the user's part of a stop: make their commit, stash or undo their changes, approve a step, or run `resume`.

## The plan

Give every step that deletes files or data, or that cannot be undone, an `approval` question, and put its id in the `needs` of the item that does the step. A destructive step with no `approval` question is not held back by the script: nobody has agreed to it, so leave it out of the plan and say so in your last message.

## During the run

The script's output says what to do at each point where nobody can reply, and names the file to read when its `next` is not enough:

- the action `ask`, or `open_questions`: do not ask; the `next` gives the `ad answer --defaults --source default_unconfirmed` command (`references/unattended-questions.md`);
- a stop, or an error that says `resolves: needs_user`: end your turn and report (`references/unattended-stop.md`);
- an item that asks the user, or whose check fails three times, keeps its work as done but not verified (`references/unattended-unverified.md`);
- the action `report`: `references/report.md`, which has the rules for a run with nobody to reply.
