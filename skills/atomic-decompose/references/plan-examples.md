# Worked plans

Read this before you write a plan for a request with more than five asks, or for a research report. Three plans: a research report, a release, and the smallest plan there is. Copy the shape, not the content.

## A research report

Request: "Use the 150 documents in corpus/ to write report.md on why churn rose in 2025. Answer the three questions in brief.md, compute the churn rate per quarter from corpus/data/, resolve what the sources contradict each other on, do not change corpus/, and tell me what the corpus cannot answer."

The steps of SKILL.md, section 1: the question is below; the requirements are the three sub-questions, the figure, the contradictions, the report, the thing to leave alone and the thing to be told; the parts are split **by sub-question**; each part is one notes item; the figure is its own item; the report is assembled last, sections first and the summary from the sections. The sources are not read to plan: item 1 surveys them (`references/planning.md`, *Planning in stages*). The two check scripts are in `references/planning.md`, *Checks*, saved beside the plan file.

```json
{"question": "Does report.md answer the three questions of brief.md from corpus/, with the churn rate computed, contradictions named, corpus/ untouched and the gaps listed?",
 "requirements": ["Q1: which customer segments left", "Q2: what they gave as the reason", "Q3: what changed in pricing and support before they left",
  "churn rate per quarter of 2025, computed from corpus/data/", "contradictions between sources are resolved and named",
  "report.md: summary first, one section per question, every claim cited", "corpus/ is left unchanged", "the user is told what the corpus cannot answer"],
 "protect": ["corpus/"],
 "check_cmd": "python3 /tmp/churn-plan/cites.py report.md && python3 /tmp/churn-plan/figures.py report.md && test \"$(grep -c '^## ' report.md)\" -ge 6",
 "items": [
  {"title": "Survey: what corpus/ holds", "covers": ["R6"], "files": ["notes/survey.md"],
   "goal": "List every file under corpus/ (the request says 150) in notes/survey.md, grouped by kind (board minutes, tickets, interviews, data, other). Read names, headings and first lines only. For each group: the files, the total size, and which of Q1, Q2, Q3 (see brief.md) it serves. End with the files that serve none.",
   "check_cmd": "for f in $(find corpus -type f); do grep -qF \"$f\" notes/survey.md || exit 1; done"},
  {"title": "Q1: segments", "covers": ["R1"], "files": ["notes/q1.md"], "depends": ["1"],
   "goal": "Answer Q1 of brief.md from the sources notes/survey.md lists for Q1, and no others. Write notes/q1.md: the answer in three sentences; then one line for each claim, ending with its source as (corpus/<file>); then '## Contradictions': each pair of sources that disagree, which you follow and why; then '## Not answered': what these sources do not say.",
   "check_cmd": "grep -q '^## Contradictions' notes/q1.md && grep -q '^## Not answered' notes/q1.md && python3 /tmp/churn-plan/cites.py notes/q1.md"},
  {"title": "Q2: reasons", "covers": ["R2"], "files": ["notes/q2.md"], "depends": ["1"], "goal": "As item 2, for Q2 and notes/q2.md.",
   "check_cmd": "grep -q '^## Contradictions' notes/q2.md && grep -q '^## Not answered' notes/q2.md && python3 /tmp/churn-plan/cites.py notes/q2.md"},
  {"title": "Q3: pricing and support", "covers": ["R3"], "files": ["notes/q3.md"], "depends": ["1"], "goal": "As item 2, for Q3 and notes/q3.md.",
   "check_cmd": "grep -q '^## Contradictions' notes/q3.md && grep -q '^## Not answered' notes/q3.md && python3 /tmp/churn-plan/cites.py notes/q3.md"},
  {"title": "Figure: churn per quarter", "covers": ["R4"], "files": ["analysis/churn.py", "notes/churn.md"], "depends": ["1"],
   "goal": "Write analysis/churn.py: it reads the customer files under corpus/data/ that notes/survey.md lists and prints one line per quarter of 2025, 'Qn 2025: <rate>%', where rate = customers lost in the quarter / customers at its start. notes/churn.md holds the script's output, the formula and the files it read.",
   "check_cmd": "python3 analysis/churn.py | grep -c 2025 | grep -qx 4 && python3 analysis/churn.py | while read -r l; do grep -qF \"$l\" notes/churn.md || exit 1; done"},
  {"title": "Report: sections", "covers": ["R5", "R6"], "files": ["report.md"], "depends": ["2", "3", "4", "5"],
   "goal": "Write report.md from notes/q1.md, notes/q2.md, notes/q3.md and notes/churn.md; do not read corpus/. One '## ' section per question and one for the churn rate, with every citation kept. A section '## Contradictions': each one from the notes and each one between two notes, which source the report follows and why. A section '## Not answered' from the notes. No summary yet.",
   "check": ["no claim without a citation", "every contradiction says which source is followed and why"],
   "check_cmd": "test \"$(grep -c '^## ' report.md)\" -ge 6 && python3 /tmp/churn-plan/cites.py report.md"},
  {"title": "Report: summary", "covers": ["R7", "R8"], "files": ["report.md"], "depends": ["6"],
   "goal": "Add the summary to report.md, under the title and above the first '## ': the answer to each question in one or two sentences, the churn rate per quarter, then what the corpus cannot answer. State nothing, and no figure, that a section below does not hold.",
   "check_cmd": "python3 /tmp/churn-plan/figures.py report.md && test -z \"$(git status --porcelain corpus)\""}]}
```

Start it with `--new-files` (every planned file is new). After the survey, before `ad next`: the survey shows 70 tickets for Q2, too many for one executor. Edit `<T>/plan.json`: item 3 becomes "Q2: reasons in interviews" with the interview files named in its goal; a new last item 8, "Q2: reasons in tickets", has `files: ["notes/q2-tickets.md"]` and `depends: ["1"]`; item 6 gets `"depends": ["2", "3", "4", "5", "8"]` and the new notes file in its goal. Then `ad plan --task <T>` and `ad next --task <T>`.

## A release

Request: a release with 11 changes. The parts are split **by deliverable**; each title starts with its part. One row is one item.

| # | title | covers | files | depends | check_cmd |
|---|---|---|---|---|---|
| 1 | Export: to_csv | R1 | orders/export.py, tests/test_export.py | | pytest -q tests/test_export.py |
| 2 | Export: --format flag | R2 | orders/cli.py, tests/test_cli.py | 1 | pytest -q tests/test_cli.py -k format |
| 3 | Client: retry on timeout | R3 | orders/client.py, tests/test_client.py | | pytest -q tests/test_client.py -k retry |
| 4 | Client: rename fetch to fetch_order | R4 | orders/, tests/ | 3 | pytest -q && ! grep -rnw fetch orders tests |
| 5 | CLI: remove --legacy | R5 | orders/cli.py, tests/test_cli.py | | pytest -q tests/test_cli.py && ! grep -rn -e --legacy orders |
| 6 | Docs: README usage | R6, R7 | README.md | 2, 5 | grep -q -e --format README.md && ! grep -q -e --legacy README.md |
| 7 | Release: version 2.4.0 | R8 | pyproject.toml, orders/__init__.py | | grep -q '2.4.0' pyproject.toml orders/__init__.py |
| 8 | Release: CHANGELOG | R9, R10, R11 | CHANGELOG.md | 1, 2, 3, 4, 5, 6, 7 | grep -q to_csv CHANGELOG.md && grep -q fetch_order CHANGELOG.md |

- R10 is "api/v1/ is left unchanged" (also `"protect": ["api/v1/"]`) and R11 is "tell me what was skipped": the last item covers both and writes a "Skipped" entry.
- Items 2 and 5 share `orders/cli.py`, so one executor does them in order. Item 4 touches what item 3 changes, so it `depends` on it. Items 1, 3 and 7 share nothing and run at the same time.
- One change, one item. "Export" is not one item with two deliverables.

## The smallest plan

Two functions in one module. Both items list the same files because the work is in the same files: one executor does them in order. This is the shape of a small job only.

```json
{"question": "Are slugify and truncate added to textutils.py, tested and listed in README.md?",
 "requirements": ["slugify(text)", "truncate(text, width)"],
 "questions": [{"type": "scope", "text": "Does truncate's width count the '…' it adds?", "default": "Yes"}],
 "check_cmd": "python3 -m unittest -q",
 "items": [
  {"title": "Add slugify", "covers": ["R1"], "files": ["textutils.py", "test_textutils.py", "README.md"],
   "goal": "Add slugify(text) after normalize_space: lowercase, runs of non-alphanumerics become one '-', no leading or trailing '-'. Test class Slugify: 'Hello, World!' -> 'hello-world', '' -> '', '--a--' -> 'a'. README: one line under Functions.",
   "check_cmd": "python3 -m unittest -q test_textutils.Slugify"},
  {"title": "Add truncate", "covers": ["R2"], "files": ["textutils.py", "test_textutils.py", "README.md"],
   "goal": "...", "check_cmd": "python3 -m unittest -q test_textutils.Truncate", "needs": ["Q1"]}]}
```

Its `goal` is all the executor gets, so look the facts up and write them in: names, places in the file, the exact behaviour, the edge cases.
