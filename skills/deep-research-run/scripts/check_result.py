#!/usr/bin/env python3
"""Check a deep-research-run result against the format in SKILL.md. Standard library only. Writes nothing.

Usage:
  python3 check_result.py <result file>     a result file
  python3 check_result.py --chat -          a chat answer, read from standard input (no file is created)

Prints one line per problem: the line number, the rule in brackets, what is wrong and what to change.
Exit 0: no problem found. Exit 1: problems were printed. Exit 2: usage error, or the file or SKILL.md cannot be read.

The format (headings and their order, statuses, tags, fields) is read from the template in ../SKILL.md, so the two
cannot disagree. What this script cannot know is listed by --help.
"""
import argparse
import re
import sys
from pathlib import Path

CANNOT = """What this script cannot check, so you still have to:
  - that a page says what a claim says, that a `Stated:` quotation is on the page and says the claim's point
    (for something absent: the absence itself), or that you read the page;
  - that a bullet is a claim: a bullet that only names a source ("Supporting source for X.") passes if it has a tag
    and a URL. Put a source on the `Source:` of the claim it supports, never in a bullet of its own;
  - an absence, a contrast or a conclusion of yours that is worded without one of these words:
    {words}
    (English only; "so" only where it opens a clause; text in `code` or "quotation marks" is not looked at);
  - that a `Stated:` quotation states the absence or contrast in its claim: the script only looks for one word of
    denial in it ({denials}, the words above), about whatever part;
  - that each acceptance point has a sub-heading and that nothing goes beyond the points;
  - that `Status:` and `Not met:` are true, that every tool error and every pass is listed, that a source is the
    primary one, and that no secret is in the result."""

# Words that mark an absence or a contrast in a claim ("not X", "no X", "without X", "rather than X"). Such a part
# is a claim of its own and is seldom on the page: in the eval runs of 0.4.0 about 20 bullets with the top tag
# carried one, and a page stated two. A claim with the top tag that holds one of these words needs a Stated
# quotation, and the quotation needs a word of denial too (ABSENT, "n't", or STATES_ABSENT), or it holds only
# the other half of the claim. SKILL.md names "not", "no", "without" and "rather than".
ABSENT = ("no", "not", "none", "never", "neither", "without", "cannot", "nothing", "nowhere", "nobody", "lacks",
          "undocumented", "rather than", "instead of")
NOT_ABSENT = ("no longer", "no more than", "no less than", "no fewer than", "no later than", "no earlier than",
              "at no charge", "at no cost", "at no extra", "at no additional",
              "when no", "if no", "when none", "if none",   # a condition, not a statement that something is absent
              "not only", "not just", "not necessarily", "whether or not")
# More ways a page states an absence. Looked for in the quotation only, where a miss costs a false flag.
STATES_ABSENT = ("nor", "unlike", "in contrast", "disabled", "unsupported", "unavailable", "unable", "missing",
                 "absent", "omitted", "omits", "excluded", "excludes", "removed", "deprecated", "prohibited",
                 "forbidden", "ignored", "ignores")
# A conclusion of the writer. With the top tag it needs a Stated quotation.
# "so" counts only where it opens a clause ("A and B, so C"; "So: ..."), not in "delayed so the rate is kept".
CONCLUDED = ("so", "therefore", "thus", "hence", "it follows", "implies", "imply", "implying", "presumably",
             "probably", "apparently", "seems")
NOT_A_CONCLUSION = ("so that", "so-called", "so far", "so on", "or so", "and so forth", "do so", "does so", "did so",
                    "doing so", "even so", "more so", "so many", "so much")
URL = re.compile(r"https?://[^\s<>\"'`)\]]+")
FILE_PATH = re.compile(r"(?:[\w.~-]+[/\\])+[\w.-]+|\b[\w-]+\.[A-Za-z][A-Za-z0-9]{0,4}\b")
NONE = re.compile(r"(?i)^(?:[-*] )?none\.?$")


class Format:
    """The result format, read from the ```markdown template of SKILL.md."""

    def __init__(self, skill_text):
        m = re.search(r"```markdown\n(.*?)```", skill_text, re.S)
        if not m:
            raise ValueError("no ```markdown template")
        lines = m.group(1).splitlines()
        head = []
        for line in lines[1:]:
            if not line.strip():
                break
            head.append(line)
        self.header = [line.split(":")[0] for line in head]            # Status, Route, Not met
        self.statuses = [s.strip() for s in head[0].split(":", 1)[1].split("|")]
        self.all_met = re.search(r'or "(\w+)"', head[-1]).group(1)     # none
        self.headings = [line for line in lines if line.startswith("## ")]
        body = {h: [] for h in self.headings}
        current = None
        for line in lines:
            if line in body:
                current = line
            elif current:
                body[current].append(line)
        answers, unverified, failures, threads, passes = (body[h] for h in self.headings)
        self.sub = next(line.split(" ")[0] for line in answers if line.startswith("#"))  # ###
        fields = []
        for line in answers + unverified:
            fields += re.findall(r"\. ([A-Z][a-z]+): ", line)
        self.fields = list(dict.fromkeys(fields))                      # Confidence, Source, Stated, Reason
        self.tag, self.source = self.fields[0], self.fields[1]
        tags = []
        for line in answers:
            for found in re.findall(self.tag + r": ([\w |]+)\.", line):
                tags += [t.strip() for t in found.split("|")]
        self.answer_tags = list(dict.fromkeys(tags))                   # high, medium
        self.top_tag = self.answer_tags[0]
        self.low_tag = re.search(self.tag + r": (\w+)\.", unverified[0]).group(1)
        unverified_fields = re.findall(r"\. ([A-Z][a-z]+): ", unverified[0])
        self.reason = unverified_fields[-1]
        self.stated = next(f for f in self.fields if f not in unverified_fields)
        self.not_run = next(line[2:].split(":")[0] for line in passes if re.match(r"- [A-Z][a-z]+ [a-z]+: ", line))
        self.pass_parts = min(line.count(",") for line in passes if not line.startswith("- " + self.not_run)) + 1
        if len(self.headings) != 5 or len(self.header) != 3 or len(self.answer_tags) < 2:
            raise ValueError("the template is not the one this script knows")


class Checker:
    def __init__(self, fmt, chat):
        self.fmt, self.chat, self.problems = fmt, chat, []

    def add(self, rule, line, text):
        self.problems.append((line, rule, text))

    # ---- the header: title, Status, Route, Not met
    def header(self, lines):
        fmt = self.fmt
        want = list(fmt.header)
        first = next((i for i, line in enumerate(lines) if line.strip()), None)
        if first is None:
            self.add("empty", 1, "the result is empty. Write it in the format of SKILL.md.")
            return None
        at = first
        if self.chat:
            if not lines[at].startswith(want[0] + ":"):
                self.add("status-first", at + 1, "a chat answer starts with the `%s:` line. Remove what comes before it; "
                         "an assumption goes under `%s` as the question it leaves open." % (want[0], fmt.headings[3]))
                at = next((i for i, line in enumerate(lines) if line.startswith(want[0] + ":")), at)
        else:
            if at != 0 or not lines[0].startswith("# ") or not lines[0][2:].strip():
                self.add("title", at + 1, "line 1 of a result file is `# <item id>: <question>`.")
                at += not lines[at].startswith(want[0] + ":")  # a wrong title line is still the title line
            else:
                at = 1
            if not (len(lines) > at and lines[at].startswith(want[0] + ":")):
                self.add("status-line", at + 1, "line 2 of a result file is the `%s:` line, with no blank line "
                         "before it." % want[0])
                at = next((i for i, line in enumerate(lines) if line.startswith(want[0] + ":")), at)
        values = {}
        for name in want:
            if at < len(lines) and lines[at].startswith(name + ":"):
                values[name] = (at + 1, lines[at][len(name) + 1:].strip())
                at += 1
            else:
                self.add("header-line", at + 1, "the `%s:` line is missing here. The first lines are %s, in that order, "
                         "one per line." % (name, ", ".join("`%s:`" % n for n in want)))
                while at < len(lines) and lines[at].startswith(tuple(n + ":" for n in want)):
                    at += 1
                break                                       # one problem; the lines after it are judged next run
        status = values.get(want[0])
        if status and status[1] not in fmt.statuses:
            self.add("status-value", status[0], "`%s: %s` is not a status. Write one of: %s."
                     % (want[0], status[1], ", ".join(fmt.statuses)))
        route = values.get(want[1])
        if route and not route[1]:
            self.add("route-empty", route[0], "`%s:` is empty. Say which route you took and why, in one line." % want[1])
        met = values.get(want[2])
        if met and not met[1]:
            self.add("not-met-empty", met[0], '`%s:` is empty. Name the acceptance points that are not met and why, '
                     'or write "%s".' % (want[2], fmt.all_met))
        elif met and status and status[1] in fmt.statuses:
            all_met = met[1].rstrip(".").lower() == fmt.all_met
            if status[1] == fmt.statuses[0] and not all_met:
                self.add("done-not-met", status[0], "`%s: %s` with points on the `%s:` line. Write `%s` only if every "
                         "acceptance point is met; otherwise `%s`." % (want[0], status[1], want[2], status[1],
                                                                     fmt.statuses[1]))
            if status[1] != fmt.statuses[0] and all_met:
                self.add("not-met-missing", met[0], "`%s: %s` needs the unmet acceptance points and the reason on the "
                         "`%s:` line." % (want[0], status[1], want[2]))
        self.status = status[1] if status else ""
        return at

    # ---- the headings: which, how often, in which order
    def sections(self, lines, start):
        fmt = self.fmt
        found, seen, last = [], {}, -1
        for i in range(start, len(lines)):
            line = lines[i]
            if line.startswith("# "):
                self.add("extra-title", i + 1, "a second `# ` title. A result has one question; remove this line.")
            if not line.startswith("## "):
                continue
            name = line.strip()
            if name not in fmt.headings:
                self.add("unknown-heading", i + 1, "`%s` is not a heading of the format. Move what is under it to one "
                         "of %s and remove it." % (name, ", ".join("`%s`" % h for h in fmt.headings)))
                found.append((i, None))
                continue
            if name in seen:
                self.add("heading-twice", i + 1, "`%s` is already on line %d. Put everything under that one."
                         % (name, seen[name] + 1))
            elif fmt.headings.index(name) < last:
                self.add("heading-order", i + 1, "`%s` is out of order. The order is %s."
                         % (name, ", ".join("`%s`" % h for h in fmt.headings)))
            else:
                last = fmt.headings.index(name)
            seen.setdefault(name, i)
            found.append((i, name))
        first = found[0][0] if found else len(lines)
        for i in range(start, first):
            if lines[i].strip():
                self.add("text-before-headings", i + 1, "only blank lines stand between the `%s:` line and the first "
                         "heading. Move this under a heading or remove it." % fmt.header[-1])
                break
        if not self.chat:
            for h in fmt.headings:
                if h not in seen:
                    after = [seen[x] for x in fmt.headings[fmt.headings.index(h) + 1:] if x in seen]
                    self.add("heading-missing", (min(after) if after else len(lines)) + 1, "`%s` is missing. A result "
                             "file has all five headings; add it here, with `None.` under it if it is empty." % h)
        elif fmt.headings[0] not in seen and self.status != fmt.statuses[2]:
            self.add("heading-missing", len(lines) + 1, "`%s` is missing. The claims go under it." % fmt.headings[0])
        out = []
        for n, (i, name) in enumerate(found):
            end = found[n + 1][0] if n + 1 < len(found) else len(lines)
            if name:
                out.append((name, i, end))
        return out

    # ---- one section: its bullets, and what else is in it
    def section(self, lines, name, at, end):
        fmt = self.fmt
        bullets, subs, none_at, in_bullet, since_sub = [], [], None, False, None
        is_answers = name == fmt.headings[0]
        for i in range(at + 1, end):
            line = lines[i]
            if not line.strip():
                in_bullet = False
            elif NONE.match(line.strip()):
                none_at, in_bullet = i, False
            elif re.match(r"[-*] \S", line):
                bullets.append([i, line[2:].strip()])
                in_bullet = True
                if is_answers and since_sub is None and not self.chat:
                    self.add("no-sub-heading", i + 1, "this claim is under no `%s` sub-heading. In a result file each "
                             "acceptance point has its own sub-heading under `%s`." % (fmt.sub, name))
                if since_sub is not None:
                    since_sub[1] += 1
            elif line.startswith("# "):
                in_bullet = False                           # a second title: sections() has reported it
            elif line.startswith("#"):
                in_bullet = False
                if is_answers and line.startswith(fmt.sub + " "):
                    since_sub = [i, 0]
                    subs.append(since_sub)
                else:
                    self.add("sub-heading-here", i + 1, "a sub-heading that the format does not have. Only `%s` takes "
                             "sub-headings, as `%s <acceptance point>`. Remove this line." % (fmt.headings[0], fmt.sub))
            elif in_bullet and not line.lstrip().startswith("|"):
                bullets[-1][1] += " " + line.strip()        # a bullet that goes on over the next line
            elif line.lstrip().startswith("|"):
                in_bullet = False
                self.add("table", i + 1, "a table under `%s`. Write each row as a bullet of the format, or remove the "
                         "table." % name)
                while i + 1 < end and lines[i + 1].lstrip().startswith("|"):
                    lines[i + 1] = ""                       # one problem for the whole table
                    i += 1
            else:
                self.add("loose-text", i + 1, "text under `%s` that is not a bullet. Make it a bullet of the format, "
                         "or remove it." % name)
        if none_at is not None and bullets:
            self.add("none-and-bullets", none_at + 1, "`None.` stands next to bullets under `%s`. Remove `None.`." % name)
        elif none_at is not None and self.chat:
            self.add("none-in-chat", at + 1, "`%s` holds only `None.`. In a chat answer, leave that heading out." % name)
        elif none_at is None and not bullets:
            self.add("empty-section", at + 1, "`%s` is empty. %s" % (name, "In a chat answer, leave that heading out."
                     if self.chat else "Write `None.` under it."))
        if is_answers:
            for i, count in subs:
                if not count:
                    self.add("empty-sub-heading", i + 1, "this sub-heading has no claim under it. Add the claim, or "
                             "remove the sub-heading and name the point on the `%s:` line." % fmt.header[-1])
            if self.chat and len(subs) == 1:
                self.add("one-sub-heading", subs[0][0] + 1, "a single sub-heading in a chat answer. With one acceptance "
                         "point, remove the sub-heading and keep the claims under `%s`." % name)
            if not bullets and self.status == fmt.statuses[0]:
                self.add("done-no-answer", at + 1, "`%s: %s` and no claim under `%s`. Add the claims, or change the "
                         "status." % (fmt.header[0], self.status, name))
        check = (self.answer, self.unverified, self.failure, self.thread, self.passes)[fmt.headings.index(name)]
        if check == self.passes:
            self.passes(bullets)
        else:
            for i, text in bullets:
                check(i + 1, text)

    def fields(self, text):
        """The claim, and the value of each field of a bullet: {'Confidence': ['high'], 'Source': ['https://...']}."""
        names = "|".join(self.fmt.fields)
        parts = re.split(r"(?<![\w`])\**(%s):\**\s*" % names, text)
        values = {}
        for name, value in zip(parts[1::2], parts[2::2]):
            values.setdefault(name, []).append(value.strip())
        return parts[0], values

    def tag_of(self, line, values, allowed, elsewhere):
        fmt = self.fmt
        tags = values.get(fmt.tag, [])
        if not tags:
            self.add("no-tag", line, "this bullet has no `%s:`. Add `%s: %s`." % (fmt.tag, fmt.tag, " | ".join(allowed)))
            return ""
        if len(tags) > 1:
            self.add("two-tags", line, "this bullet has `%s:` %d times. Write one claim per bullet, each with its own "
                     "tag and source." % (fmt.tag, len(tags)))
        tag = re.match(r"[\w-]*", tags[0].lstrip("*_`")).group(0).lower()
        if tag not in allowed:
            self.add("tag-value", line, "`%s: %s` does not belong here. %s" % (fmt.tag, tag or tags[0][:20], elsewhere))
        return tag

    # ---- a claim under ## Answers
    def answer(self, line, text):
        fmt = self.fmt
        claim, values = self.fields(text)
        tag = self.tag_of(line, values, fmt.answer_tags, "Under `%s` a claim is %s; a `%s` claim goes under `%s` with "
                          "a `%s:`." % (fmt.headings[0], " or ".join(fmt.answer_tags), fmt.low_tag, fmt.headings[1],
                                        fmt.reason))
        sources = values.get(fmt.source)
        several = "One `%s:` takes several URLs, with a space between." % fmt.source
        if not values.get(fmt.tag) and not sources:
            self.problems = [p for p in self.problems if p[:2] != (line, "no-tag")]
            self.add("not-a-claim", line, "this bullet has no `%s:` and no `%s:`, so it is not a claim. If it names "
                     "sources, move each URL to the `%s:` of the claim it supports and remove this bullet; do not "
                     "make a claim out of it. %s If it is a claim, add `%s: %s. %s: <URL>` to it."
                     % (fmt.tag, fmt.source, fmt.source, several, fmt.tag, " | ".join(fmt.answer_tags), fmt.source))
        elif not sources:
            self.add("no-source", line, "this claim has no `%s:` (spelled so, also with several pages). Add the URL of "
                     "each page it rests on, or the file path. %s" % (fmt.source, several))
        elif not any(URL.search(s) or FILE_PATH.search(re.sub(r"\([^)]*\)", "", s)) for s in sources):
            self.add("source-no-url", line, "`%s: %s` holds no URL and no file path. Write the URL of every page this "
                     "claim rests on, in full, even when a bullet above has it already. %s Do not give a source "
                     "a bullet of its own." % (fmt.source, sources[0][:60], several))
        if (tag or sources) and not re.search(r"[^\W\d_]{2}", re.sub(URL, " ", claim)):
            self.add("no-claim", line, "this bullet has no claim before its fields. If it only names a source, move "
                     "the URL to the `%s:` of the claim it supports and remove this bullet. %s" % (fmt.source, several))
        stated = values.get(fmt.stated)
        quoted = stated and re.search(r"[\"\u201c\u00ab]\s*\S+(?:\s+\S+)+\s*[\"\u201d\u00bb]", stated[0])
        if stated and not quoted:
            self.add("stated-no-quote", line, "`%s:` needs the page's own words in quotation marks, two words or more. "
                     "If the page has no such words, remove `%s:` and tag the claim `%s`." % (fmt.stated, fmt.stated,
                                                                                            fmt.answer_tags[1]))
        absent, concluded = marker(claim, ABSENT), marker(claim, CONCLUDED)
        if tag != fmt.top_tag or not (absent or concluded):
            return
        split = ("put the absence or contrast in a bullet of its own, tagged `%s` and worded as what it rests on "
                 "(\"the three pages read do not mention X\"), and leave the part a page states in this one"
                 % fmt.answer_tags[1])
        if not stated:
            self.add("high-unstated", line, "this claim is tagged `%s` and says \"%s\", which marks an absence, a "
                     "contrast or a conclusion of yours. There are two ways out. (1) The page has a sentence that "
                     "says this: keep `%s` and quote that sentence, `%s: \"<the page's words>\".` before `%s:`. The "
                     "quotation must hold every part of the claim; for something absent, the absence itself. (2) No "
                     "page says it: %s; a conclusion (\"A and B, so C\") takes `%s` as a whole. Rewording the claim "
                     "to lose the word, or deleting a true part of it, is not a way out."
                     % (fmt.top_tag, absent or concluded, fmt.top_tag, fmt.stated, fmt.source, split,
                        fmt.answer_tags[1]))
        elif absent and quoted and not marker(stated[0], ABSENT + STATES_ABSENT, quotation=True):
            self.add("stated-no-absence", line, "this claim says \"%s\" (an absence or a contrast), and its `%s:` "
                     "quotation has no word of denial, so it holds only the other part of the claim. There are two "
                     "ways out. (1) No page states the absence: %s. (2) A page states it: quote that sentence in "
                     "`%s:`. Deleting or rewording the absence is not a fix." % (absent, fmt.stated, split, fmt.stated))

    # ---- a claim under ## Unverified
    def unverified(self, line, text):
        fmt = self.fmt
        _, values = self.fields(text)
        self.tag_of(line, values, [fmt.low_tag], "Under `%s` every claim is `%s`; a claim you verified goes under `%s`."
                    % (fmt.headings[1], fmt.low_tag, fmt.headings[0]))
        if not any(values.get(fmt.source, [])):
            self.add("unverified-no-source", line, 'this claim has no `%s:`. Add the URL, or `%s: none`.'
                     % (fmt.source, fmt.source))
        if not any(values.get(fmt.reason, [])):
            self.add("no-reason", line, "this claim has no `%s:`. Say why it could not be confirmed." % fmt.reason)

    def failure(self, line, text):
        if not re.match(r"[^:]*\S: +\S", text):
            self.add("failure-form", line, "a failure is `- <Tool>: <error, word for word>`. Name the tool, then the "
                     "error it returned.")

    def thread(self, line, text):
        if "?" not in text:
            self.add("thread-no-question", line, "this open thread is a statement. If it leaves a question open "
                     "that someone can answer and that would change the result, word it as that question, "
                     "`- <question>?: <why it matters>`. If it does not (a rule you followed, a note on your own "
                     "work), remove it: a statement dressed as a question is not a thread.")

    def passes(self, bullets):
        fmt = self.fmt
        ran = []
        for i, text in bullets:
            if re.match(r"\**%s\b" % fmt.not_run, text):
                if not re.match(r"\**%s:\**\s*[^:]*\S:\s*\S" % fmt.not_run, text):
                    self.add("not-run-form", i + 1, "write `- %s: <engine and tool, or \"no tool\">: <why, and what the "
                             "brief must say to allow it>`: two colons, with the tool between them." % fmt.not_run)
            else:
                ran.append(i)
                parts = [p for p in text.split(",") if p.strip()]
                if len(parts) < fmt.pass_parts - 1 or not re.search(r"\d", text):
                    self.add("pass-form", i + 1, "a pass is `- <engine and tool>, <mode or size>, <minutes>, <id if one "
                             "was returned>`, with commas between. A pass that was not run starts with `%s:`."
                             % fmt.not_run)
        if len(ran) > 2:
            self.add("three-passes", ran[2] + 1, "`%s` lists %d passes. At most two passes are run, and a retry counts "
                     "as one." % (fmt.headings[4], len(ran)))

    def run(self, text):
        lines = [line.rstrip() for line in text.lstrip("\ufeff").splitlines()]
        self.status = ""
        start = self.header(lines)
        for name, at, end in ([] if start is None else self.sections(lines, start)):
            self.section(lines, name, at, end)
        return sorted(set(self.problems))


def marker(text, words, quotation=False):
    """The first of the words in the text, or ''. In a claim, code and quotations are not read; in a quotation,
    everything is, and "n't" counts as a word."""
    plain = text if quotation else re.sub(r"`[^`]*`|\"[^\"]*\"|\u201c[^\u201d]*\u201d|https?://\S+", " ", text)
    plain = re.sub(r"[*_]", "", plain.replace("\u2019", "'")).lower()
    if not quotation:
        for phrase in NOT_ABSENT + NOT_A_CONCLUSION:
            plain = plain.replace(phrase, " ")
    for word in words:
        before = r"(?:^|[,;:.(\u2013\u2014]|\band)\s*" if word == "so" else r"(?<![\w'-])"
        if re.search(before + re.escape(word) + r"(?![\w'-])", plain):
            return word
    contracted = re.search(r"\w+n't(?![\w'-])", plain) if "not" in words else None
    return contracted.group(0) if contracted else ""


def load_format(skill_md=None):
    path = Path(skill_md) if skill_md else Path(__file__).resolve().parent.parent / "SKILL.md"
    return Format(path.read_text(encoding="utf-8"))


def check(text, chat=False, fmt=None):
    """The problems of a result, as (line number, rule, what to change), sorted by line."""
    return Checker(fmt or load_format(), chat).run(text)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # a Windows console may not be UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description="Check a deep-research-run result against the format in SKILL.md. Prints one line per problem "
                    "with its line number and what to change. Writes nothing.",
        epilog="Exit 0: no problem found. 1: problems were printed. 2: usage error or unreadable file.\n\n"
               + CANNOT.format(words=", ".join(ABSENT + ("...n't",) + CONCLUDED), denials=", ".join(STATES_ABSENT)),
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("result", help="the result file, or - to read the result from standard input")
    parser.add_argument("--chat", action="store_true",
                        help="the result is a chat answer: no title line, and empty headings are left out")
    args = parser.parse_args(argv)
    try:
        fmt = load_format()
    except (OSError, ValueError, AttributeError, IndexError, StopIteration) as e:
        print("check_result: cannot read the format from SKILL.md next to scripts/ (%s). Keep the script in the "
              "skill's folder." % e, file=sys.stderr)
        return 2
    try:
        raw = sys.stdin.buffer.read() if args.result == "-" else Path(args.result).read_bytes()
        text = raw.decode("utf-8")
    except OSError as e:
        print("check_result: cannot read %s (%s)." % (args.result, e.strerror or e), file=sys.stderr)
        return 2
    except UnicodeDecodeError:
        print("check_result: %s is not UTF-8. Write the result as UTF-8." % args.result, file=sys.stderr)
        return 2
    problems = check(text, args.chat, fmt)
    for line, rule, what in problems:
        print("line %d [%s]: %s" % (line, rule, what))
    if problems:
        print("%d to fix. Change the result and run this again." % len(problems), file=sys.stderr)
        return 1
    print("ok: the format holds. Not checked: that each page says what its claim says (see --help).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
