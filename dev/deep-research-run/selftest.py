#!/usr/bin/env python3
"""Checks that the parts of deep-research-run agree with each other. Standard library only.

Run: python3 dev/deep-research-run/selftest.py   (exit 0 = all checks hold, 1 = an assertion failed)
"""
import contextlib
import importlib.util
import io
import json
import re
import sys
import tempfile
from pathlib import Path

DEV = Path(__file__).resolve().parent
SKILL = DEV.parent.parent / "skills" / "deep-research-run"
HEADINGS = ["## Answers", "## Unverified", "## Failures", "## Open threads", "## Passes"]
FIELDS = {"Status:", "Route:", "Not met:", "Confidence:", "Source:", "Reason:", "Not run:", "Stated:"}  # the result's fields
BRIEF_WORDS = {"Request:", "Result:", "Judged by:", "Done:"}  # examples of a brief's wording, not result fields
PAID = "paid calls are allowed"  # the words a brief allows a paid call with; planners use the same
CHECKER = "scripts/check_result.py"  # the script the checklist has the agent run on the result
MAX_CHARS = 11913  # the size of SKILL.md at 0.2.0. Move situation-specific text to a reference; ask before raising.

# A result file and a chat answer that keep every rule. Each bad result below is one of them with one change.
GOOD = """# R1: Which of A and B supports X?
Status: done
Route: 4, a comparison across two official manuals.
Not met: none

## Answers
### Support in A
- A supports X since version 2. Confidence: high. Source: https://a.example/docs
- A has no Y. Confidence: high. Stated: "Y is not available". Source: https://a.example/docs
### Support in B
- The two B pages read do not mention X. Confidence: medium. Source: https://b.example/one https://b.example/two
- B reads `x = no` from its settings, so that X stays off. Confidence: high. Source: settings/b.toml
- B uses a leaky bucket: excess is delayed so the rate is kept, at no charge, not only at night, whether or not it is busy, and when no slot is left it waits. Confidence: high. Source: https://b.example/one
- B does not drop excess requests. Confidence: high. Stated: "excess requests are delayed, unlike in a token bucket". Source: https://b.example/one
- B runs without a daemon. Confidence: high. Stated: "B no longer needs a daemon". Source: https://b.example/one
- B supports X, so it supports Z. Confidence: high. Stated: "Z comes with X". Source: https://b.example/two

## Unverified
- B plans X for version 3. Confidence: low. Source: https://blog.example/b. Reason: one blog post, not confirmed.

## Failures
- fetch: 403 Forbidden

## Open threads
- Does B support X behind a flag?: it would change the comparison.

## Passes
- engine quick_research, quick, 4 minutes, id 12
- Not run: engine detailed_research: longer than 5 minutes; the brief must name a time budget.
"""
GOOD_EMPTY = GOOD.split("## Unverified")[0] + "".join("## %s\nNone.\n\n" % h for h in (
    "Unverified", "Failures", "Open threads", "Passes"))
GOOD_CHAT = """Status: done
Route: 2, one page holds it.
Not met: none

## Answers
- A supports X since version 2. Confidence: high. Source: https://a.example/docs
"""
FIRST = "- A supports X since version 2. Confidence: high. Source: https://a.example/docs\n"
ABSENT = '- A has no Y. Confidence: high. Stated: "Y is not available". Source: https://a.example/docs\n'
LOW = "- B plans X for version 3. Confidence: low. Source: https://blog.example/b. Reason: one blog post, not confirmed.\n"
# The words the script takes for an absence or a contrast in a claim, and the further ones in a quotation. They were
# chosen on the saved eval answers (CHANGELOG, 0.4.0), so a change to them in the script fails here.
CLAIM_WORDS = ("no", "not", "none", "never", "neither", "without", "cannot", "nothing", "nowhere", "nobody", "lacks",
               "undocumented", "rather than", "instead of")
QUOTATION_WORDS = ("nor", "unlike", "in contrast", "disabled", "unsupported", "unavailable", "unable", "missing",
                   "absent", "omitted", "omits", "excluded", "excludes", "removed", "deprecated", "prohibited",
                   "forbidden", "ignored", "ignores")
# (the one rule the result breaks, the good result it starts from, the text to replace, the replacement).
# An empty text to replace means the replacement is the whole result.
BAD = (
    ("empty", GOOD, "", "\n"),
    ("status-first", GOOD_CHAT, "Status: done", "Here is what I found.\n\nStatus: done"),
    ("title", GOOD, "# R1: Which", "R1: Which"),
    ("status-line", GOOD, "X?\nStatus", "X?\n\nStatus"),
    ("header-line", GOOD, "Route: 4, a comparison across two official manuals.\n", ""),
    ("status-value", GOOD, "Status: done", "Status: complete"),
    ("route-empty", GOOD, "Route: 4, a comparison across two official manuals.", "Route:"),
    ("not-met-empty", GOOD, "Not met: none", "Not met:"),
    ("done-not-met", GOOD, "Not met: none", "Not met: support in B, no page says it"),
    ("not-met-missing", GOOD, "Status: done", "Status: partial"),
    ("extra-title", GOOD, "## Failures", "# R2: A second question\n\n## Failures"),
    ("unknown-heading", GOOD, "## Passes", "## Sources\n- https://a.example/docs\n\n## Passes"),
    ("heading-twice", GOOD, "## Passes", "## Failures\nNone.\n\n## Passes"),
    ("heading-order", GOOD, "## Failures\n- fetch: 403 Forbidden\n\n## Open threads\n"
     "- Does B support X behind a flag?: it would change the comparison.\n", "## Open threads\n"
     "- Does B support X behind a flag?: it would change the comparison.\n\n## Failures\n- fetch: 403 Forbidden\n"),
    ("text-before-headings", GOOD, "Not met: none\n", "Not met: none\nSummary: A supports X and B may.\n"),
    ("heading-missing", GOOD, "## Failures\n- fetch: 403 Forbidden\n\n", ""),
    ("heading-missing", GOOD_CHAT, "## Answers\n" + FIRST, ""),
    ("no-sub-heading", GOOD, "### Support in A\n", ""),
    ("sub-heading-here", GOOD, "## Unverified\n", "## Unverified\n### Plans\n"),
    ("sub-heading-here", GOOD, "### Support in B", "#### Support in B"),
    ("table", GOOD, "## Open threads\n", "## Open threads\n| Product | X |\n|---|---|\n| A | yes |\n\n"),
    ("loose-text", GOOD, "## Answers\n", "## Answers\nA supports X and B may.\n"),
    ("none-and-bullets", GOOD, "## Failures\n", "## Failures\nNone.\n"),
    ("none-in-chat", GOOD_CHAT, FIRST, FIRST + "\n## Failures\nNone.\n"),
    ("empty-section", GOOD, "- fetch: 403 Forbidden\n", ""),
    ("empty-section", GOOD_CHAT, FIRST, FIRST + "\n## Failures\n"),
    ("empty-sub-heading", GOOD, "\n## Unverified", "### Support in C\n\n## Unverified"),
    ("one-sub-heading", GOOD_CHAT, "## Answers\n", "## Answers\n### Support in A\n"),
    ("done-no-answer", GOOD, GOOD.split("## Answers\n")[1].split("\n## Unverified")[0], "None.\n"),
    ("no-tag", GOOD, FIRST, FIRST.replace(" Confidence: high.", "")),
    ("two-tags", GOOD, FIRST, FIRST.replace("Source:", "It is fast. Confidence: medium. Source:")),
    ("tag-value", GOOD, FIRST, FIRST.replace("high", "low")),
    ("tag-value", GOOD, FIRST, FIRST.replace("high", "certain")),
    ("tag-value", GOOD, LOW, LOW.replace("low", "medium")),
    ("no-source", GOOD, FIRST, FIRST.replace(" Source: https://a.example/docs", "")),
    ("no-source", GOOD, FIRST, FIRST.replace("Source:", "Sources:")),
    ("source-no-url", GOOD, FIRST, FIRST.replace("https://a.example/docs", "the three pages above")),
    ("stated-no-quote", GOOD, ABSENT, ABSENT.replace('"Y is not available"', "the manual says so")),
    ("stated-no-quote", GOOD, ABSENT, ABSENT.replace('"Y is not available"', '"no"')),
    ("high-unstated", GOOD, ABSENT, ABSENT.replace(' Stated: "Y is not available".', "")),
    ("high-unstated", GOOD, FIRST, FIRST.replace("version 2.", "version 2, so it supports Z.")),
    ("high-unstated", GOOD, FIRST, FIRST.replace("A supports X", "The A manual doesn\u2019t mention a plugin for X")),
    ("high-unstated", GOOD, FIRST, FIRST.replace("A supports X", "So: A alone supports X")),
    ("high-unstated", GOOD, FIRST, FIRST.replace("A supports X", "A uses a leaky bucket, not a token bucket,")),
    ("high-unstated", GOOD, FIRST, FIRST.replace("version 2.", "version 2 rather than through a plugin.")),
    ("high-unstated", GOOD, FIRST, FIRST.replace("A supports X", "A isn't a plugin and supports X")),
    # A quotation that holds only the stated half of the claim.
    ("stated-no-absence", GOOD, ABSENT, ABSENT.replace('"Y is not available"', '"A ships with X"')),
    ("stated-no-absence", GOOD, FIRST, FIRST.replace("version 2.", "version 2, without a plugin.").replace(
        " Source:", ' Stated: "X is built into A since version 2". Source:')),
    ("stated-no-absence", GOOD_CHAT, FIRST, FIRST.replace("A supports X", "A, not B, supports X").replace(
        " Source:", ' Stated: "A supports X since version 2". Source:')),
    ("not-a-claim", GOOD, FIRST, FIRST + "- Supporting sources: https://a.example/docs https://a.example/more\n"),
    ("not-a-claim", GOOD, FIRST, FIRST + "- A is fast.\n"),
    ("no-claim", GOOD, FIRST, FIRST + "- Confidence: high. Source: https://a.example/more\n"),
    ("no-claim", GOOD, FIRST, FIRST + "- https://a.example/more. Confidence: medium. Source: https://a.example/more\n"),
    ("high-unstated", GOOD_CHAT, FIRST, FIRST.replace("A supports X", "None of the three uses X")),
    ("unverified-no-source", GOOD, LOW, LOW.replace(" Source: https://blog.example/b.", "")),
    ("no-reason", GOOD, LOW, LOW.replace(" Reason: one blog post, not confirmed.", "")),
    ("failure-form", GOOD, "- fetch: 403 Forbidden", "- the fetch failed"),
    ("thread-no-question", GOOD, "- Does B support X behind a flag?: it", "- B may support X behind a flag: it"),
    ("not-run-form", GOOD, "- Not run: engine detailed_research: longer", "- Not run, longer"),
    ("pass-form", GOOD, "- engine quick_research, quick, 4 minutes, id 12", "- one quick pass on the engine"),
    ("three-passes", GOOD, "## Passes\n", "## Passes\n- engine quick_research, quick, 3 minutes\n"
     "- engine quick_research, quick, 5 minutes\n"),
)


def check_the_checker(text: str, template: str, checklist: str) -> None:
    """The script the checklist names reads its format from SKILL.md and catches each rule it has, one by one."""
    sys.dont_write_bytecode = True  # importing the script must leave no cache in the skill's folder
    path = SKILL / CHECKER
    spec = importlib.util.spec_from_file_location("check_result", str(path))
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)

    # The checklist has the agent run it, for a file and for a chat answer, until it exits 0.
    step = [line for line in checklist.splitlines() if CHECKER in line]
    assert len(step) == 1 and "--chat -" in step[0] and "exits 0" in step[0] and "Fix every line" in step[0], \
        "the checklist must say: run the script (also on a chat answer), fix what it prints, report at exit 0"
    assert "(absent, or your conclusion)" in checklist and '"the pages above" is not a source' in checklist, \
        "the checklist must say what to do for the two rules the 0.3.0 eval run broke"
    # What the 0.4.0 eval run showed the script cannot hold alone: sources made into bullets, quotations that do
    # not say the claim, claims reworded to get past the word list, and a result changed after the last run.
    for words in ("a source gets no bullet of its own", "must hold every part of the claim", "Never reword a claim",
                  "changed nothing since"):
        assert words in checklist, f"the checklist lacks: {words}"

    # One format: what the script reads from the template is what this selftest holds the template to.
    fmt = checker.load_format()
    assert fmt.headings == HEADINGS, f"the script reads the headings {fmt.headings}"
    assert fmt.header == ["Status", "Route", "Not met"], f"the script reads the first lines {fmt.header}"
    assert fmt.statuses == template.splitlines()[1][len("Status: "):].split(" | "), "the script reads other statuses"
    assert (fmt.answer_tags, fmt.low_tag) == (["high", "medium"], "low"), "the script reads other tags"
    assert {f + ":" for f in fmt.header + fmt.fields + [fmt.not_run]} == FIELDS, \
        f"the script reads the fields {fmt.header + fmt.fields + [fmt.not_run]}"
    assert (fmt.tag, fmt.source, fmt.stated, fmt.reason) == ("Confidence", "Source", "Stated", "Reason")
    assert (fmt.sub, fmt.all_met, fmt.pass_parts) == ("###", "none", 4), "the script reads another template"
    for wrong in (text.replace("## Failures", "## Errors"), text.replace("```markdown", "```text")):
        try:
            fmt_wrong = checker.Format(wrong)
        except (ValueError, AttributeError, IndexError, StopIteration):
            continue
        assert fmt_wrong.headings != HEADINGS, "the script does not read its headings from SKILL.md"

    # The words SKILL.md names for an absent or concluded claim are words the script looks for.
    verify = re.search(r"(?ms)^## \d\. Verify\n(.*?)(?=^## )", text).group(1)
    rule = re.search(r'An absence or a contrast \(([^)]+)\) gets its own bullet, medium: ', verify)
    assert rule, "step 4 must say that an absence or a contrast gets its own bullet"
    named = re.findall(r'"([\w ]+) X"', rule.group(1))
    assert named == ["not", "no", "without", "rather than"] and set(named) <= set(checker.ABSENT), \
        f"step 4 names {named}, which the script does not all look for"
    assert "No bullet mixes a stated fact with an unstated absence" in verify, "step 4 must forbid the mixed bullet"
    assert 'A high claim with one of these words or "so" quotes the page: `Stated: ' in verify \
        and "so" in checker.CONCLUDED, "step 4 must say when a high claim quotes the page"
    assert "the page's statement of it" in verify, "step 4 must say what the quotation of an absence holds"
    assert '- <Absence, contrast or "so" claim>. Confidence: high. Stated: ' in template, \
        "the template's Stated line must name the claims step 4 names"
    assert "A rule you followed is not a thread" in checklist, "the checklist must keep rules out of the open threads"

    # The good results pass; each bad one breaks its own rule and no other.
    for name, good in (("file", GOOD), ("file with empty headings", GOOD_EMPTY), ("chat", GOOD_CHAT)):
        found = checker.check(good, chat=good is GOOD_CHAT, fmt=fmt)
        assert not found, f"the good {name} result fails: {found}"
    for rule, good, old, new in BAD:
        assert not old or good.count(old) == 1, f"{rule}: the text to replace is not there once: {old!r}"
        bad = good.replace(old, new) if old else new
        found = checker.check(bad, chat=good is GOOD_CHAT, fmt=fmt)
        assert {r for _, r, _ in found} == {rule}, f"a result that breaks only {rule} gives: {found}"
        for line, _, what in found:
            if rule == "high-unstated":
                assert "(1)" in what and "(2)" in what and "not a way out" in what, "the message must name both ways out"
            if rule == "stated-no-absence":
                assert all(w in what for w in ("(1)", "(2)", "bullet of its own", "is not a fix")), \
                    "the message must say to split or to quote the absence, and that deleting it is no fix"
            if rule in ("high-unstated", "stated-no-absence"):
                assert "bullet of its own" in what, f"{rule}: the message must say to split the absence off"
            if rule == "thread-no-question":
                assert "remove it" in what and "is not a thread" in what, "the message must not invite a junk thread"
            if rule in ("not-a-claim", "no-claim", "no-source", "source-no-url"):
                assert "takes several URLs" in what, f"{rule}: the message must say where a second source goes"
            assert 1 <= line <= len(bad.splitlines()) + 1 and len(what) > 20, f"{rule}: no line or no advice: {found}"
    # Each word that marks an absence or a contrast is looked for in a claim, and each word of denial in a quotation.
    assert checker.ABSENT == CLAIM_WORDS and checker.STATES_ABSENT == QUOTATION_WORDS, \
        "the script's word lists changed: measure the saved answers again, then change the lists here"
    for word in CLAIM_WORDS:
        found = checker.check(GOOD.replace(FIRST, FIRST.replace("A supports X", "A, %s B, supports X" % word)), fmt=fmt)
        assert [r for _, r, _ in found] == ["high-unstated"], f'"{word}" in a high claim with no quotation: {found}'
    for word in CLAIM_WORDS + QUOTATION_WORDS + ("isn't", "doesn\u2019t"):
        quoted = ABSENT.replace("Y is not available", "A is %s B" % word)
        assert not checker.check(GOOD.replace(ABSENT, quoted), fmt=fmt), f'a quotation with "{word}" states an absence'
    # Every rule in the script has a bad result above, so a rule added without one fails here.
    in_script = set(re.findall(r'self\.add\("([\w-]+)"', path.read_text(encoding="utf-8")))
    assert in_script == {rule for rule, _, _, _ in BAD}, \
        f"rules with no bad result, or bad results with no rule: {sorted(in_script ^ {r for r, _, _, _ in BAD})}"

    # The command line: 0 clean, 1 problems (one line each, with the line number), 2 unreadable; it writes nothing.
    def run(*argv, stdin=""):
        out, err, old_stdin = io.StringIO(), io.StringIO(), sys.stdin
        sys.stdin = io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")), encoding="utf-8")
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    code = checker.main(list(argv))
                except SystemExit as e:
                    code = e.code
        finally:
            sys.stdin = old_stdin
        return code, out.getvalue(), err.getvalue()

    with tempfile.TemporaryDirectory() as tmp:
        result = Path(tmp) / "R1.md"
        result.write_bytes(GOOD.encode("utf-8"))
        assert run(str(result))[0] == 0, "a good result file must exit 0"
        result.write_bytes(GOOD.replace("- fetch: 403 Forbidden", "- the fetch failed").encode("utf-8"))
        code, out, _ = run(str(result))
        assert code == 1 and re.fullmatch(r"line 22 \[failure-form\]: .+\n", out), f"exit {code}, printed {out!r}"
        assert result.read_bytes() == GOOD.replace("- fetch: 403 Forbidden", "- the fetch failed").encode("utf-8")
        assert [p.name for p in Path(tmp).iterdir()] == ["R1.md"], "the script wrote a file"
        result.write_bytes(GOOD.encode("utf-16"))
        assert run(str(result))[0] == 2, "a file that is not UTF-8 must exit 2"
        assert run(str(Path(tmp) / "missing.md"))[0] == 2, "a missing file must exit 2"
    assert run("--chat", "-", stdin=GOOD_CHAT)[0] == 0, "a good chat answer on standard input must exit 0"
    assert run("-", stdin=GOOD_CHAT)[0] == 1, "a chat answer checked as a file must exit 1"
    assert run()[0] == 2 and run("--no-such-flag", "x")[0] == 2, "a usage error must exit 2"
    code, out, _ = run("--help")
    assert code == 0 and "cannot check" in out and "Exit 0" in out, "--help must say what the script cannot check"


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

    check_the_checker(text, template, checklist)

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
