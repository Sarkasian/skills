# Unattended runs: the plan's questions

Read this when the action is `ask`, or the error is `open_questions`, and nobody can reply. `<T>` is the task folder.

Do not ask. Run `ad answer --defaults --source default_unconfirmed --task <T>`, then `ad next --task <T>`. Each default is recorded as not confirmed by the user, and the summary lists it in `unconfirmed_defaults`.

- Never run `ad answer --defaults` without `--source default_unconfirmed` here: it records that the user accepted the defaults.
- `open_questions` from `next` means the round is not recorded yet: run the `answer` command above, then `next` again.
- A question with no default stays open, and `next` answers `open_questions` again. Treat that as a stop: `references/unattended-stop.md`.
- **An `approval` question is never answered by a default.** `answer --defaults --source default_unconfirmed` leaves it open (`left_open`), and `next` goes ahead with the items that do not need it. The item that deletes, or does what cannot be undone, is not started. When the rest is finished the task stops for the question: that is a stop too. `references/unattended.md` says how to plan such a step.
