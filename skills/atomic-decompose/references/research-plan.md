# Worked plan: a research report

Read this before you write a plan for a research report. Copy the shape, not the content. The method is in `references/research-items.md`.

Request: "Use the 150 documents in corpus/ to write report.md on why churn rose in 2025. Answer the three questions in brief.md, compute the churn rate per quarter from corpus/data/, resolve what the sources contradict each other on, do not change corpus/, and tell me what the corpus cannot answer."

The steps of SKILL.md, section 1: the question is below; the requirements are the three sub-questions, the figure, the contradictions, the report, the thing to leave alone and the thing to be told; the parts are split **by sub-question**; each part is one notes item; the figure is its own item; the report is assembled last, sections first and the summary from the sections.

The sources are not read to plan. They are sized with commands (`find corpus -type f | wc -l`, `du -sk corpus/*`, `head -5` of two files), and item 1 surveys them. This is the first plan; the second stage is below.

## The files you write

```
<a folder outside the workspace>/
  plan.json
  request.txt
  checks/survey.py  sections.py  cites.py  recomputed.py  figures.py
```

`{checks}` in a `check_cmd` is the folder `checks/` beside the plan file. `ad start` copies it to `<T>/checks/` and runs the scripts from there, so a check is a file and no quote inside JSON needs escaping.

## The first plan

```json
{"question": "Does report.md answer the three questions of brief.md from corpus/, with the churn rate computed, contradictions named, corpus/ untouched and the gaps listed?",
 "requirements": ["Q1: which customer segments left", "Q2: what they gave as the reason", "Q3: what changed in pricing and support before they left",
  "churn rate per quarter of 2025, computed from corpus/data/", "contradictions between sources are resolved and named",
  "report.md: summary first, one section per question, every claim cited", "corpus/ is left unchanged", "the user is told what the corpus cannot answer"],
 "protect": ["corpus/"],
 "check_cmd": "python3 {checks}/cites.py report.md corpus && python3 {checks}/figures.py report.md",
 "items": [
  {"title": "Survey: what corpus/ holds", "covers": ["R6"], "files": ["notes/survey.md"], "extend_plan": true,
   "goal": "Write notes/survey.md: one table, one row per group of files in corpus/ (a folder, or one kind of file in it), at most 40 rows, with the columns: group | files (a path pattern and the count) | size | serves (Q1, Q2 or Q3 of brief.md, the churn figure, or none) | open (what the names and first lines leave unclear). Use ls, wc -c and the first lines of at most three files per group; read no file in full.",
   "check_cmd": "python3 {checks}/survey.py notes/survey.md corpus"},
  {"title": "Q1: segments", "covers": ["R1"], "files": ["notes/q1.md"], "depends": ["1"],
   "goal": "Answer Q1 of brief.md from the sources notes/survey.md lists for Q1, and no others. Write notes/q1.md: the answer in three sentences; then one line for each claim, ending with its source as (corpus/<file>); then '## Contradictions': each pair of sources that disagree, which you follow and why, or 'None found.'; then '## Not answered': what these sources do not say.",
   "check_cmd": "python3 {checks}/sections.py notes/q1.md Contradictions 'Not answered' && python3 {checks}/cites.py notes/q1.md corpus"},
  {"title": "Q2: reasons", "covers": ["R2"], "files": ["notes/q2.md"], "depends": ["1"], "goal": "As item 2, for Q2 and notes/q2.md.",
   "check_cmd": "python3 {checks}/sections.py notes/q2.md Contradictions 'Not answered' && python3 {checks}/cites.py notes/q2.md corpus"},
  {"title": "Q3: pricing and support", "covers": ["R3"], "files": ["notes/q3.md"], "depends": ["1"], "goal": "As item 2, for Q3 and notes/q3.md.",
   "check_cmd": "python3 {checks}/sections.py notes/q3.md Contradictions 'Not answered' && python3 {checks}/cites.py notes/q3.md corpus"},
  {"title": "Figure: churn per quarter", "covers": ["R4"], "files": ["analysis/churn.py", "notes/churn.md"], "depends": ["1"],
   "goal": "Write analysis/churn.py: it reads the customer files under corpus/data/ that notes/survey.md lists and prints one line per quarter of 2025, 'Qn 2025: <rate>%', where rate = customers lost in the quarter / customers at its start. notes/churn.md holds the script's output, the formula and the files it read.",
   "check_cmd": "python3 {checks}/recomputed.py analysis/churn.py notes/churn.md"},
  {"title": "Report: sections", "covers": ["R5", "R6"], "files": ["report.md"], "depends": ["2", "3", "4", "5"],
   "goal": "Write report.md from notes/q1.md, notes/q2.md, notes/q3.md and notes/churn.md; do not read corpus/. The sections '## Segments', '## Reasons', '## Pricing and support' and '## Churn rate', with every citation kept. A section '## Contradictions': each one from the notes and each one between two notes, which source the report follows and why. A section '## Not answered' from the notes. No summary yet.",
   "check": ["no claim without a citation", "every contradiction says which source is followed and why"],
   "check_cmd": "python3 {checks}/sections.py report.md Segments Reasons 'Pricing and support' 'Churn rate' Contradictions 'Not answered' && python3 {checks}/cites.py report.md corpus"},
  {"title": "Report: summary", "covers": ["R7", "R8"], "files": ["report.md"], "depends": ["6"],
   "goal": "Add the summary to report.md, under the title and above the first '## ': the answer to each question in one or two sentences, the churn rate per quarter, then what the corpus cannot answer. State nothing, and no figure, that a section below does not hold. Change nothing under corpus/.",
   "check_cmd": "python3 {checks}/figures.py report.md"}]}
```

- Item 1 has `"extend_plan": true`: when it is done, the script has you plan the rest from its result before any other item starts.
- Every planned file is new. No flag is needed: `corpus/`, which the plan names in `protect`, is under the root.
- Each notes item has `files`, so its notes are committed and stay as the report's evidence. This works whether the sources are committed, uncommitted or the folder has no git: `references/research-items.md`, *Notes: a file or a result*.

## The check scripts

Each prints what is wrong and exits with 1, or exits with 0.

```python
# survey.py <survey file> <folder>: the survey has a table, and names every folder under <folder>
import os, sys
text = open(sys.argv[1], encoding="utf-8").read()
rows = [l for l in text.splitlines() if l.startswith("|") and l.count("|") >= 6 and not set(l) <= set("|-: ")]
dirs = [os.path.join(d, n).replace(os.sep, "/") for d, ns, _ in os.walk(sys.argv[2]) for n in ns] or [sys.argv[2]]
missing = [d for d in dirs if d not in text]
sys.exit("no table with the five columns" if len(rows) < 2 else f"not in the survey: {missing}" if missing else 0)
```

```python
# sections.py <file> <heading>...: the file has a "## <heading>" line for each heading, with text under it
import re, sys
text = open(sys.argv[1], encoding="utf-8").read()
missing = [h for h in sys.argv[2:] if not re.search(rf"^## {re.escape(h)}[ \t]*\n+[^#\s]", text, re.M)]
sys.exit(f"missing or empty: {missing}" if missing else 0)
```

```python
# cites.py <file> <folder>: there is a citation, and every "(<folder>/...)" names a file that exists
import os, re, sys
cites = re.findall(rf"\(({re.escape(sys.argv[2])}/[^)\s]+)\)", open(sys.argv[1], encoding="utf-8").read())
missing = [c for c in cites if not os.path.isfile(c)]
sys.exit("no citations" if not cites else f"no such file: {missing}" if missing else 0)
```

```python
# recomputed.py <script> <file>: the script runs, and every line it prints is in the file
import subprocess, sys
run = subprocess.run([sys.executable, sys.argv[1]], capture_output=True, text=True)
lines = [l.strip() for l in run.stdout.splitlines() if l.strip()]
text = open(sys.argv[2], encoding="utf-8").read()
lost = [l for l in lines if l not in text]
sys.exit(run.stderr or "the script printed nothing" if run.returncode or not lines else f"not in the file: {lost}" if lost else 0)
```

```python
# figures.py <file>: the summary (the text before the first "## ") has figures, and each is in a section too
import re, sys
summary, _, rest = open(sys.argv[1], encoding="utf-8").read().partition("\n## ")
figures = re.findall(r"\d+(?:[.,]\d+)*%?", summary)
lost = [n for n in figures if n not in rest]
sys.exit("no figure in the summary" if not figures else f"only in the summary: {lost}" if lost else 0)
```

## The second stage

`ad next` after the survey prints the action `extend_plan`. Read `notes/survey.md` only. Say it shows 70 tickets for Q2, too many for one executor. Edit `<T>/plan.json`:

- items 2 to 5: the goal names the sources by path, in place of "the sources notes/survey.md lists" ("corpus/interviews/exit-*.md and corpus/data/customers-2025-q*.csv, and no others");
- item 3 becomes "Q2: reasons in interviews", with the interview files in its goal;
- a new last item with `"id": "n1"`, "Q2: reasons in tickets": `"files": ["notes/q2-tickets.md"]`, `"depends": ["1"]`, the ticket files in its goal, and the check of item 3 on its own file;
- item 6 gets `"depends": ["2", "3", "4", "5", "n1"]` and the new notes file in its goal.

Then `ad plan --task <T>` (it prints the number the new item got, and repeats the warnings of `start`) and `ad next --task <T>`. If the survey shows that the plan stands as it is: `ad plan --task <T> --stands`.
