#!/usr/bin/env python3
"""Find the script lines that hold each config name a skill's docs use.

Usage: python3 scripts/config_check.py <skill-dir> <name> [<name> ...]

<name> is a config file name, key, environment variable, flag or default value that SKILL.md, a reference or an
example of the skill names, written as the script would hold it (`.deploy.json`, `default_region`, `DEPLOY_REGION`,
`--region`, `us-east-1`). You give the names: the script does not guess which words of the docs are config.
Everything after <skill-dir> is a name, also one that starts with `--`.

It searches every text file under <skill-dir>/scripts/ for each name (exact text, case-sensitive) and prints JSON:
  read_by         per name, the hits as "scripts/<file>:<line>: <the line>"
  named_in        per name, where SKILL.md, references/ and assets/ hold it, as "<file>:<line>"
  no_script_line  the names with no hit under scripts/: no script reads them, so delete them from the files in named_in

A hit shows where to look, not that the value is read: open each line (a comment or a help text is not a read).
Exit codes: 0 every name has a script line, 1 some name has none, 2 bad input.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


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
    out = {"read_by": read_by, "named_in": {n: hits(skill, docs, n, False) for n in names},
           "no_script_line": [n for n in names if not read_by[n]]}
    print(json.dumps(out, indent=2))
    return 1 if out["no_script_line"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
