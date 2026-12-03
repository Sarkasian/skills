# Read-only items and research jobs

Read this when the plan has a read-only item (research, a comparison), or when the job is research: a question answered from many sources, with a report at the end. `<T>` is the task folder, as in SKILL.md.

## A read-only item

A read-only item has no `files`. Give it `check`: the points you will judge its result by.

- Its executor writes the result to `<T>/results/<id>.md`; the brief names the path. The file may be as long as the result needs: nothing cuts it.
- An item that `depends` on it is told to read that file. The result is not copied into the later brief.
- It may not change a workspace file, and a new file it leaves in the workspace is not committed: the report lists it as left over. An item that must leave a file there is not read-only: give it `files`.
- Read-only items run in the workspace folder itself, at the same time as each other, with or without git.

## The research method

1. **Requirements:** one per sub-question, one per figure to compute, one for the report, and one each for what to leave alone and what the user wants to be told (what the sources cannot answer).
2. **Parts: by sub-question.** Split a sub-question by source group only when it has more sources than one executor can read in one sitting.
3. **Survey first**, when you have not read the sources: `references/planning.md`, *Planning in stages*.
4. **One notes item for each part.** It reads only its own sources and writes: the answer in a few sentences first; then the evidence, one line for each claim, ending with its source ("(corpus/2025-03-board.md)"); then `## Contradictions`, each pair of sources that disagree, which one it follows and why; then `## Not answered`, what its sources do not say.
5. **A figure is computed, never read off.** Its item writes a small script that reads the data and prints the figure, and the notes hold that output and the formula.
6. **Contradictions are resolved and named.** A notes item settles those inside its sources. The assembly item settles those between parts, and says in the report which source it follows and why. Never pick one silently.
7. **Synthesis last.** The item for the report's sections `depends` on every notes item, reads the notes and not the sources, and keeps every citation.
8. **The summary is written from the sections**, as its own item after them: it states nothing, and no figure, that a section does not hold. What the user wanted to be told comes from the `## Not answered` sections.

`references/plan-examples.md` has this as a whole plan, and `references/planning.md`, *Checks*, has checks for notes and reports.

## Notes: a file or a result

- **The folder is a git repository and the sources are committed:** each notes item has `files: ["notes/<part>.md"]` and a `check_cmd` on that file. The notes are committed, the parts run at the same time, and the notes stay as the report's evidence.
- **No git, or the sources are not committed:** make the notes items read-only. Their results are in `<T>/results/`, and they still run at the same time. Only the report is an item with `files`. Items with `files` take turns without git, and in a git repository a parallel item works in a copy that holds only committed files, so it would not find the sources. Do not commit the user's sources yourself.

## A research engine or a long pass

Read-only items run at the same time, so chain research items that share one local research engine with `depends`. If an item may run a long research pass, allow it in its `goal` with a time limit: "A deep-research pass is allowed, up to <N> minutes." That allows a long pass, not a paid one. Add "and paid calls are allowed" only when the user has agreed to the cost; the `deep-research-run` skill looks for those words.
