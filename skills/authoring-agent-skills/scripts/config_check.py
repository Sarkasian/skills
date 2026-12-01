#!/usr/bin/env python3
"""Put the docs lines that say where a setting comes from beside the script lines that hold the same names.

Usage: python3 scripts/config_check.py <skill-dir> <name> [<name> ...]

<name> is a config file name, key, environment variable, flag or default value that SKILL.md, a reference or an
example of the skill names, written as the script would hold it (`.deploy.json`, `default_region`, `DEPLOY_REGION`,
`--region`, `us-east-1`). You give the names: the script does not guess which words of the docs are config.
Give every name of every place in the docs that says where a value comes from, the per-provider references included.
Everything after <skill-dir> is a name, also one that starts with `--`.

It searches every text file under <skill-dir>/scripts/ for each name (exact text, case-sensitive) and prints JSON:
  command         the names searched, as given
  docs_lines      every line of SKILL.md, references/ and assets/ that holds a name, as "<file>:<line>: <the line>"
  read_by         per name, the hits as "scripts/<file>:<line>: <the line>"
  named_in        per name, where the docs hold it, as "<file>:<line>"
  no_script_line  the names with no hit under scripts/: no script reads them
  next            what to do with this output

A hit shows where to look, not that the value is read: open each line (a comment or a help text is not a read).
The script cannot see a source the docs give in words and you did not name ("from the plan", "the profile default"):
read each line of docs_lines whole, and for every source it gives find the script line that reads it.
Exit codes: 0 every name has a script line, 1 some name has none, 2 bad input.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


NEXT = ("Read each line of docs_lines whole. For every one that says where a value comes from, write the sources it gives, in its "
        "order, each with the script file:line from read_by that reads it. A source with no such line (also one given in words: "
        "a plan, a profile, a default) is deleted from the docs or implemented; then run this again. Paste this output and "
        "that list into the report under 'Config check'.")


def hits(skill: Path, files: list[Path], name: str, text: bool) -> list[str]:
    out = []
    for f in files:
        try:
            lines = f.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue  # not a text file
        where = f.relative_to(skill).as_posix()
        out += [f"{where}:{n}" + (f": {line.strip()[:160]}" if text else "") for n, line in enumerate(lines, 1) if name in line]
    return out


def main(argv: list[str]) -> int:
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__.strip())
        return 0
    if len(argv) < 2:
        print("usage: config_check.py <skill-dir> <name> [<name> ...]  (--help for what a name is)", file=sys.stderr)
        return 2
    skill, names = Path(argv[0]), list(dict.fromkeys(argv[1:]))
    if not (skill / "SKILL.md").is_file():
        print(f"{skill}: no SKILL.md there, so not a skill folder", file=sys.stderr)
        return 2
    if "" in names:
        print("an empty name matches every line: give the name as the docs write it", file=sys.stderr)
        return 2

    def under(*folders: str) -> list[Path]:
        return sorted(f for d in folders for f in (skill / d).rglob("*") if f.is_file() and "__pycache__" not in f.parts)

    scripts, docs = under("scripts"), [skill / "SKILL.md", *under("references", "assets")]
    read_by = {n: hits(skill, scripts, n, True) for n in names}
    named = {n: hits(skill, docs, n, True) for n in names}
    order = {f.relative_to(skill).as_posix(): i for i, f in enumerate(docs)}
    lines = sorted({h for found in named.values() for h in found}, key=lambda h: (order[h.split(":")[0]], int(h.split(":")[1])))
    out = {"command": "config_check.py <skill-dir> " + " ".join(names), "docs_lines": lines, "read_by": read_by,
           "named_in": {n: [":".join(h.split(":")[:2]) for h in found] for n, found in named.items()},
           "no_script_line": [n for n in names if not read_by[n]], "next": NEXT}
    print(json.dumps(out, indent=2))
    return 1 if out["no_script_line"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
