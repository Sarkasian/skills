# Planning: files, checks, stages

Read this before you write a plan when a deliverable is not code (a report, notes, data), when the material is too large to read before planning, or when items share files or symbols, or an installed skill fits an item. `<T>` is the task folder, as in SKILL.md. Worked plans are in `references/build-plan.md` and `references/research-plan.md`.

## Files and order

- In `files`, `dir/` covers a folder.
- Items that share a file run in order in one executor. Items that share none run at the same time, each without the others' changes. So give separable parts separate files, but do not force a split: the script decides what runs at once.
- Items that change the same symbol, or where one's check needs another's change (a rename and its callers and tests), are one item or chained with `depends`.
- `depends: ["<id>"]` makes an item wait for another's result (its `id`, or its position from 1). It only orders the items. What the later item gets is one line in its brief: "Builds on item N, <title>: read <its files, or its result file> before you start". It gets the place, never the content, so the earlier item must leave what the later one needs in a file.
- An item that several items depend on (a survey, a shared helper) is finished before any of them starts. They start after it, at the same time where their files allow, and until then `ad plan` can still edit them.
- A plan whose files are all new (notes, a report) needs no flag when the root holds something else the plan names: a `protect` path, or a path in a goal or a check. With nothing of the plan there, `start` takes the root for a wrong one (`files_not_found`) and prints the command to rerun, which adds `--new-files`.
- Items that write run at the same time only in a git repository with nothing uncommitted under the root, each in a copy that holds the committed files. With uncommitted or untracked files there (sources the user has not committed), and without git, they take turns in the main folder, and the script says so (`in_place`, `no_git`). That is safe and needs nothing from you: never commit the user's files to get parallel runs.
- **`skill`**: the name of an installed skill that fits the item, if one does.

## Checks

A check is a command that fails while the work is missing or wrong, and passes on any correct result.

- **Code:** the repository's own test command as one string, narrowed to the item where possible. Where no test would fail (a rename, a removal, docs), add a search: `python3 -m unittest -q && ! grep -rn old_name src README.md`.
- **A report, notes or data.** Check the shape and the consistency, which a command can see:
  - the file exists and has its required sections: `test -s notes/q1.md && grep -q '^## Contradictions' notes/q1.md`;
  - every citation names a file that exists;
  - every figure in the summary appears in a section below it;
  - a figure is recomputed: a small script in the item's `files` reads the data and prints the figure, and the check compares that output with the file: `python3 {checks}/recomputed.py analysis/churn.py notes/churn.md`;
  - a list is complete: `python3 {checks}/survey.py notes/survey.md corpus`.
- **What a command cannot see** (is the answer right, is it well argued) goes in `check`: a list of points, which the executor reads as "Judged by". No command enforces them, so also write them into the `goal`.
- **Not a check:**
  - a script that does the item's work again and compares with values you typed by hand. You have not done the work when you plan, so those values are guesses, and correct work fails them. Compare the result with the data or with itself, never with your expectation of the answer;
  - a command that passes before the work is done (`true`, `test -d .`), or one that only another item's work can make pass.
- **A check longer than one line, or with quotes in it, is a script.** Write it into a folder `checks/` beside the plan file and name it in `check_cmd` as `{checks}/<name>`: `"check_cmd": "python3 {checks}/cites.py notes/q1.md"`. Nothing in it needs JSON escapes then. `start` copies the folder to `<T>/checks/`, so the scripts are still there in a later session, and `{checks}` stands for that folder. A script that a check names and the folder does not hold is refused before anything runs (`plan_invalid`). After `start`, add or change a script in `<T>/checks/` itself. The check runs in the item's work folder, so paths in its arguments start at the root. `references/research-plan.md` has five such scripts.

## Planning in stages

Use this when the material does not fit one reading (a corpus, a large codebase, a long log).

1. **Size it with a command; do not read it.** `find corpus -type f | wc -l`, `du -sh corpus/*`, `ls corpus/* | head -40`, and `head -5` of two or three files. That is all the first plan needs.
2. Write the top of the plan from the request alone: the question, the requirements, the parts.
3. **Item 1 is the survey**, with `"extend_plan": true`. Its result is bounded: one table in `notes/survey.md`, one row per group of files (a folder, or one kind of file in it), at most 40 rows, with the columns group, files (a path pattern and the count), size, serves (which part), open (what the names and first lines leave unclear). Its goal tells the executor to use `ls`, `wc` and the first lines of at most three files per group, and to read no file in full. It `covers` the requirement of the final document.
4. **A large corpus has several surveys.** With more than about 200 files or a dozen top folders, plan one survey item per top folder, each with `"extend_plan": true` and its own `notes/survey-<folder>.md`.
5. One item for each part, with `depends` on the survey, and the last item with `depends` on the parts. A part's goal names the survey, not the sources: "the sources `notes/survey.md` lists for Q2". The plan is then whole before anything is read: every requirement has an item.
6. Run `ad start`. Only the survey starts. When it is done, `ad next` prints the action `extend_plan` and starts nothing else: read the survey (not the sources) and edit `<T>/plan.json`. Put the real source paths into each part's goal. Split a part with more than one deliverable, or with more sources than one executor reads in one sitting (about a dozen documents), into several items, each with its own notes file. Give a new item an `id` of your own (`"n1"`) and put that id in the `depends` of the item that needs it. Then `ad plan --task <T>`, which prints the plan's warnings again, then `ad next --task <T>`. `ad plan --stands --task <T>` is only for a survey that shows the plan stands as it is: a plain `ad plan` that changes nothing starts no item.
7. Do the same by hand after any later item whose result changes what is left to do: edit `<T>/plan.json`, `ad plan`, `ad next`.

Never copy what a source says into a later item's goal. The goal says which files to read and what to produce; the executor reads them.
