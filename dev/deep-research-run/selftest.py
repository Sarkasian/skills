#!/usr/bin/env python3
"""Checks that the parts of deep-research-run agree with each other. Standard library only.

Run: python3 dev/deep-research-run/selftest.py   (exit 0 = all checks hold, 1 = an assertion failed)
"""
import json
import re
from pathlib import Path

DEV = Path(__file__).resolve().parent
SKILL = DEV.parent.parent / "skills" / "deep-research-run"
HEADINGS = ["## Answers", "## Unverified", "## Failures", "## Open threads", "## Passes"]
FIELDS = {"Status:", "Route:", "Not met:", "Confidence:", "Source:", "Reason:", "Not run:"}  # the result's fields
BRIEF_WORDS = {"Request:", "Result:", "Judged by:", "Done:"}  # examples of a brief's wording, not result fields
PAID = "paid calls are allowed"  # the words a brief allows a paid call with; planners use the same
MAX_CHARS = 11913  # the size of SKILL.md at 0.2.0. Move situation-specific text to a reference; ask before raising.


def main() -> None:
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    # The result template and the checklist must use the same five headings, in the template's order.
    template = re.search(r"```markdown\n(.*?)```", text, re.S).group(1)
    assert re.findall(r"(?m)^## .+$", template) == HEADINGS, "template headings changed"
    checklist = "\n".join(line for line in text.splitlines() if line.startswith("- [ ]"))
    for h in HEADINGS:
        assert f"`{h}`" in checklist, f"checklist does not name {h}"
    assert set(re.findall(r"`(## [^`]+)`", text)) <= set(HEADINGS), "SKILL.md names a heading the template lacks"
    assert template.splitlines()[1].startswith("Status: "), "Status must be the template's second line"

    # The chat rule and the file rule do not contradict: only a result file must have all five headings, the chat
    # answer leaves the empty ones out, and `Status:` comes first in both.
    sentences = re.split(r"(?<=[.:])\s+", text.replace(template, ""))
    five = [s for s in sentences if re.search(r"(?i)\b(all )?five headings\b", s)]
    assert five and all("file" in s for s in five), "a rule about all five headings must say it is for the result file"
    assert not any(re.search(r"(?i)headings? (is|are) always present", s) for s in sentences), \
        "no rule may say the headings are always present: a chat answer leaves the empty ones out"
    chat = [s for s in sentences if "In the chat" in s]
    assert len(chat) == 1 and "leave out" in chat[0] and "`None.`" in chat[0], "the chat rule must leave out empty headings"
    assert "in the chat, with the `Status:` line first and nothing before it" in text, "the chat answer starts at Status"

    # Every field a rule names is in the template, and the template's tags are the ones step 4 defines.
    for f in FIELDS:
        assert f in template, f"the template lacks the field {f}"
    docs = text.replace(template, "") + "".join(
        q.read_text(encoding="utf-8") for q in sorted((SKILL / "references").glob("*.md")))
    named_fields = {m + ":" for m in re.findall(r"`([A-Z][a-z]+(?: [a-z]+)?):[^`]*`", docs)}
    assert named_fields <= FIELDS | BRIEF_WORDS, f"a field the template lacks: {sorted(named_fields - FIELDS - BRIEF_WORDS)}"
    answers, unverified = (template.split(h + "\n")[1].split("\n## ")[0] for h in HEADINGS[:2])
    assert "Confidence: high | medium." in answers and "low" not in answers, "## Answers takes high and medium only"
    assert "Confidence: low." in unverified and "Reason:" in unverified, "## Unverified takes low, with a reason"
    verify = re.search(r"(?ms)^## \d\. Verify\n(.*?)(?=^## )", text).group(1)
    assert re.findall(r"(?m)^- \*\*(\w+)\*\*:", verify) == ["high", "medium", "low"], "step 4 must define the three tags"
    assert "You have read a page when" in verify, "step 4 must say what counts as having read a page"
    assert "A claim that no page states is medium at most" in verify, "step 4 must cap absent and inferred claims"
    assert "opened" not in text, "SKILL.md says 'read', which step 4 defines; 'opened' is not defined"

    # A pass that was not run has a place, and the words that allow a paid call are the same everywhere.
    passes = template.split("## Passes\n")[1]
    assert "- Not run: " in passes, "## Passes must have a line for a pass that was not run"
    never = re.search(r"(?ms)^## Never\n(.*?)(?=^## )", text).group(1)
    assert "`Not run:`" in never and "`Not run:`" in checklist, "the never rule and the checklist must name Not run:"
    assert f'"{PAID}"' in never, f"the never rule must quote: {PAID}"
    limits = (SKILL / "references" / "pass-limits.md").read_text(encoding="utf-8")
    assert f'"{PAID}"' in limits, f"references/pass-limits.md must quote: {PAID}"

    # A limit on the whole item covers a run with no pass too, so its pointer comes before the steps.
    pointer = text.find("limits the time of the whole item, read `references/pass-limits.md`")
    assert 0 <= pointer < text.index("\n## 1. "), "the item-limit pointer must come before step 1"
    for part in ("## A limit on the whole item", "**With no pass.**", "## The procedure for a pass",
                 "Check the tool, once", "**Stop rule.**", "## A pass that fails"):
        assert part in limits, f"references/pass-limits.md lacks: {part}"
    assert limits.index("## A limit on the whole item") < limits.index("## The procedure for a pass"), \
        "the item limit comes first in references/pass-limits.md: a run with no pass reads only that"

    # SKILL.md is loaded on every run, so it does not grow.
    assert len(text) <= MAX_CHARS, f"SKILL.md is {len(text)} characters (limit {MAX_CHARS})"

    # Every reference is named in SKILL.md and exists, and no reference sends the reader to another one.
    named = set(re.findall(r"references/[\w.-]+\.md", text))
    on_disk = {f"references/{p.name}" for p in (SKILL / "references").glob("*.md")}
    assert named == on_disk, f"references named {sorted(named)} but on disk {sorted(on_disk)}"
    for ref in on_disk:
        assert "references/" not in (SKILL / ref).read_text(encoding="utf-8"), f"{ref} points at another reference"

    # Every status and route that the skill, a reference or an eval names is one the skill defines.
    statuses = set(template.splitlines()[1][len("Status: "):].split(" | "))
    assert all(s.isalpha() for s in statuses), f"the template's status line is malformed: {sorted(statuses)}"
    steps = {n: (title, body) for n, title, body in re.findall(r"(?ms)^## (\d)\. ([^\n]+)\n(.*?)(?=^## |\Z)", text)}
    routes = set(re.findall(r"(?m)^\| (\d)\. ", text))
    assert steps and routes, "numbered steps or route rows not found"
    everything = text.replace(template, "") + (DEV / "evals" / "evals.json").read_text(encoding="utf-8")
    for ref in on_disk:
        everything += (SKILL / ref).read_text(encoding="utf-8")
    found = set(re.findall(r"Status: (\w+)", everything))
    assert found <= statuses, f"unknown status: {sorted(found - statuses)}"
    found = {n for pair in re.findall(r"\b[Rr]outes? (\d)(?: to (\d))?", everything) for n in pair if n}
    assert found <= routes, f"unknown route: {sorted(found - routes)}"

    # Every step reference points at the step that holds what the reference says is there. A range ("steps 1
    # to 5") needs both ends to exist. Any other reference must be worded in one of the ways below, and the step
    # it names must then be the one with that title or that text, so a wrong number fails even if the step exists.
    points_at = (
        (r"check in step (\d)|step (\d) checks?\b", "text", "Check the tool"),
        (r"route \d of step (\d)", "text", "| Route |"),
        (r"go to step (\d) with `Status|as step (\d) says", "text", "```markdown"),
        (r"skip step (\d)|\| Step (\d)\. \|", "title", "Research"),
        (r"through step (\d)|(?:searches|waits) and step (\d)", "title", "Verify"),
    )
    placed = set()
    for m in re.finditer(r"\b[Ss]teps (\d) to (\d)", everything):
        assert m.group(1) in steps and m.group(2) in steps, f"unknown step in: {m.group(0)}"
        placed.add(m.start(1))
    assert f"steps 1 to {max(steps)} in order" in text, "the opening line must name every step"
    for pattern, where, needle in points_at:
        for m in re.finditer(pattern, everything):
            group = next(g for g in range(1, (m.lastindex or 0) + 1) if m.group(g))
            title, body = steps.get(m.group(group), ("", ""))
            assert needle == title if where == "title" else needle in body, \
                f"'{m.group(0)}' names step {m.group(group)}, which does not hold: {needle}"
            placed.add(m.start(group))
    for m in re.finditer(r"\b[Ss]teps? (\d)", everything):
        assert m.start(1) in placed, \
            f"a step reference the selftest cannot place: ...{everything[max(0, m.start() - 40):m.end() + 20]!r}"

    # The core names no engine tool as Server:tool; that belongs in the engine reference.
    assert "local-deep-research:" not in text, "Server:tool names belong in references/local-deep-research.md"

    # One version, in SKILL.md and at the top of the changelog.
    version = re.search(r"(?m)^  version: (\S+)$", text).group(1)
    newest = re.search(r"(?m)^## (\d+\.\d+\.\d+)", (DEV / "CHANGELOG.md").read_text(encoding="utf-8")).group(1)
    assert version == newest, f"SKILL.md says {version}, changelog says {newest}"

    # Every fixture an eval names exists.
    evals = json.loads((DEV / "evals" / "evals.json").read_text(encoding="utf-8"))["evals"]
    for case in evals:
        for f in case["files"]:
            assert (DEV / f).is_file(), f"eval {case['id']} names a missing file: {f}"
    assert len({c["id"] for c in evals}) == len(evals), "eval ids must be unique"

    # The evals use the skill's words: a page is read, not opened, and a paid call is allowed in the same words.
    expectations = [e for case in evals for e in case["expectations"]]
    assert not any(re.search(r"\bopen(ed|s)?\b", e) for e in expectations), "an eval says 'opened'; step 4 defines 'read'"
    assert any(PAID in e for e in expectations), f"no eval checks the words: {PAID}"
    quoted = {m for e in expectations for m in re.findall(r"'([A-Z][a-z]+(?: [a-z]+)?:)'", e)}
    assert quoted <= FIELDS | BRIEF_WORDS, f"an eval names a field the template lacks: {sorted(quoted - FIELDS - BRIEF_WORDS)}"

    print("selftest: all checks hold")


if __name__ == "__main__":
    main()
