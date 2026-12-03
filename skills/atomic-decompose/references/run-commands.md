# Commands you run unprompted

Read this during a run when the work changes, when you make a real choice between options, or when an item that is not finished needs new direction. `<T>` is the task folder, as in SKILL.md.

- **The work changes** (a discovery, or the user rescopes): edit `<T>/plan.json`, then run `ad plan --task <T>`. It adds new items and edits items that have not started. To drop one, give it `"status": "dropped"`. To end one that the user said to leave undone, give it `"status": "failed"` and `"failure": "<the user's words>"`. A check that has failed is changed, and its item dropped, only after the user answered a question about it (`check_locked` in `references/recovery.md`). When the user asks for something new that the task's requirements do not cover, read `references/continuing.md`.
- **The review** (the action `finish` with `review`): add an item only for a finding that leaves a requirement unmet or a result wrong, one item for all such findings on one finished item's files, titled `Fix <that item's title>`. Wording, format and style are gaps you name in the report.
- **A real choice between options**: `ad decide --question "<choice>" --chosen "<option>" --reject "<option>::<why it lost>" --criteria <Q-ids> --task <T>`, with `--because "<evidence>"` when no question holds the criteria.
- **New direction for an item not yet finished**: `ad annotate --item <id> --note "<direction>" --task <T>`. Its next brief carries the note. A running item reads it only on a retry.
