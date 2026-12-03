# Planning: files, checks, stages

Read this before you write a plan when a deliverable is not code (a report, notes, data), when the material is too large to read before planning, or when items share files or symbols, or an installed skill fits an item. `<T>` is the task folder, as in SKILL.md. Worked plans are in `references/plan-examples.md`.

## Files and order

- In `files`, `dir/` covers a folder.
- Items that share a file run in order in one executor. Items that share none run at the same time, each without the others' changes. So give separable parts separate files, but do not force a split: the script decides what runs at once.
- Items that change the same symbol, or where one's check needs another's change (a rename and its callers and tests), are one item or chained with `depends`.
- `depends: ["<id>"]` makes an item wait for another's result (its `id`, or its position from 1). It only orders the items. What the later item gets is one line in its brief: "Builds on item N, <title>: read <its files, or its result file> before you start". It gets the place, never the content, so the earlier item must leave what the later one needs in a file.
- An item that several items depend on (a survey, a shared helper) is finished before any of them starts. They start after it, at the same time where their files allow, and until then `ad plan` can still edit them.
- When every planned file is new, add `--new-files` to `ad start`.
- **`skill`**: the name of an installed skill that fits the item, if one does.

## Checks

A check is a command that fails while the work is missing or wrong, and passes on any correct result.

- **Code:** the repository's own test command as one string, narrowed to the item where possible. Where no test would fail (a rename, a removal, docs), add a search: `python3 -m unittest -q && ! grep -rn old_name src README.md`.
- **A report, notes or data.** Check the shape and the consistency, which a command can see:
  - the file exists and has its required sections: `test -s notes/q1.md && grep -q '^## Contradictions' notes/q1.md`;
  - every citation names a file that exists;
  - every figure in the summary appears in a section below it;
  - a figure is recomputed: a small script reads the data and prints the figure, and the check compares that output with the file. The script is part of the item's `files`, so it stays with the result: `python3 analysis/churn.py | while read -r l; do grep -qF "$l" notes/churn.md || exit 1; done`;
  - a list is complete: `for f in $(find corpus -type f); do grep -qF "$f" notes/survey.md || exit 1; done`.
- **What a command cannot see** (is the answer right, is it well argued) goes in `check`: a list of points, which the executor reads as "Judged by". No command enforces them, so also write them into the `goal`.
- **Not a check:**
  - a script that does the item's work again and compares with values you typed by hand. You have not done the work when you plan, so those values are guesses, and correct work fails them. Compare the result with the data or with itself, never with your expectation of the answer;
  - a command that passes before the work is done (`true`, `test -d .`), or one that only another item's work can make pass.
- A check longer than one line goes in a script file beside the plan file, outside the workspace, called by its full path: `python3 /tmp/plan-x/cites.py notes/q1.md`. Nothing in it needs JSON escapes then. The check runs in the item's work folder, so paths in its arguments start at the root. Two that fit most reports:

```python
# cites.py <file>: there is a citation, and every "(corpus/...)" names a file that exists
import os, re, sys
cites = re.findall(r"\((corpus/[^)\s]+)\)", open(sys.argv[1], encoding="utf-8").read())
missing = [c for c in cites if not os.path.exists(c)]
sys.exit("no citations" if not cites else f"no such file: {missing}" if missing else 0)
```

```python
# figures.py <file>: the summary (the text before the first "## ") has figures, and each is in a section too
import re, sys
summary, _, rest = open(sys.argv[1], encoding="utf-8").read().partition("\n## ")
figures = re.findall(r"\d+(?:[.,]\d+)*%?", summary)
lost = [n for n in figures if n not in rest]
sys.exit("no figure in the summary" if not figures else f"only in the summary: {lost}" if lost else 0)
```

## Planning in stages

Use this when the material does not fit one reading (a corpus, a large codebase, a long log). Do not read it to plan. Count it and list it (`find`, `wc`, `ls`), and let an item read it.

1. Write the top of the plan from the request alone: the question, the requirements, the parts.
2. Item 1 is the survey. Its goal: list what is there, grouped, with the size of each group and the part each group serves, from names, headings and first lines only. It writes `notes/survey.md` (or is read-only, see `references/research-items.md`) and `covers` the requirement of the final document.
3. One item for each part, with `depends` on the survey, and the last item with `depends` on the parts. A part's goal names its sources, not their content: "the sources `notes/survey.md` lists for Q2". The plan is then complete before anything is read: every requirement has an item.
4. Run `ad start`. Only the survey starts.
5. When the survey's `done` says to run `next`, do this first: read the survey, then edit `<T>/plan.json`. Put the real source names into each part's goal. Split a part with more sources than one executor can read in one sitting (about a dozen documents) into several items by source group, each with its own notes file. Add new items at the end of `items`; an item that needs one names it in `depends` by its position in the list. Then run `ad plan --task <T>`, then `ad next --task <T>`.
6. Do the same after any later item whose result changes what is left to do.

Never copy what a source says into a later item's goal. The goal says which files to read and what to produce; the executor reads them.
