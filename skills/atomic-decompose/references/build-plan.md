# Worked plans: a build

Read this before you write a plan for a request with more than five asks. Two plans: a release, and the smallest plan there is. Copy the shape, not the content. A research report is in `references/research-plan.md`.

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
