# Changelog

SemVer. Major: rename, trigger-scope change, removed script/flag, config schema break. Minor: new optional config/reference, deprecation. Patch: wording fixes that pass evals.

## 0.4.0 (2026-12-01)

Not tagged. The skill now has a script that checks the result, and the agent must run it before it reports. It is a minor version: a new script, a new optional field (`Stated:`) and a new reference; the trigger scope, the routes and the limits for a pass are unchanged. The evals have not been rerun with this version, so whether agents run the script and fix what it lists is untested.

Why: in the eval run for 0.3.0 (the entry below) the wording alone did not hold. In 3 of 3 runs a claim about something absent or a conclusion was tagged `Confidence: high`, in 2 of 3 a bullet gave "the three pages above" as its source, and other slips of the format came and went between runs.

The script, `scripts/check_result.py`:
- `python3 <dir>/scripts/check_result.py <result file>` for a result file; `--chat -` reads a chat answer from standard input, so no file is created. It prints one line per problem, `line N [rule]: what is wrong and what to change`. Exit 0 clean, 1 problems, 2 usage error or unreadable input. It writes nothing. Standard library only, Python 3.9 or later.
- It reads the format (first lines, statuses, headings and their order, fields, tags, the `Not run:` line) from the template in SKILL.md each time it runs, so there is one copy of the format. Without SKILL.md beside it, it exits 2.
- 40 rules: the title and the three first lines; the five headings, once each and in order (in a chat answer, no heading that holds only `None.` and no single sub-heading); no table, loose text or other sub-heading; under `## Answers` one `Confidence: high | medium` and a `Source:` with an http(s) URL or a file path on every bullet; under `## Unverified` `Confidence: low`, a source and a reason; a failure as `<Tool>: <error>`; an open thread as a question; a pass with its parts, a `Not run:` line with its two parts, at most two passes; `Status: done` only with `Not met: none` and a claim.
- **Absent and concluded claims.** A script cannot know whether a claim is about something absent or is a conclusion, so it goes by the words: a bullet tagged `high` whose claim holds "no", "not", "none", "never", "without", "so", "because", "therefore", "likely" or another word of the script's two lists must quote the page in a new field, `Stated: "<the page's own words>"`, or be tagged `medium`. Text in code or in quotation marks is not looked at. This asks for a quotation also when the page does say "X is not supported"; that is the price of a check that can be made.

What the script cannot check, and its `--help` says so: that a page says what a claim says, that a `Stated:` quotation is on the page, or that the page was read; an absent or concluded claim worded without one of the listed words, or not in English; that each acceptance point has a sub-heading and nothing goes beyond the points; that `Status:` and `Not met:` are true; that every tool error and every pass is listed; that a source is the primary one; secrets.

SKILL.md:
- Step 4: a high claim that says "no", "not" or "so" quotes the page with `Stated:`. The template has a line for it.
- Checklist: write the URL out on every bullet ("the pages above" is not a source); before `Confidence: high`, find the page's sentence that says the claim, and with none write `Confidence: medium`; run the script, fix every line it prints, run it again, report only when it exits 0.
- `compatibility` names Python 3.9 or later for the check.
- To stay within the size limit, three texts that one situation needs moved, word for word, to the new `references/dead-ends.md`: what to do with no tool that returns a page's text, with no search tool, and what `Status: unanswerable` means. SKILL.md points at it in step 1 and before `Status: unanswerable`. The two pointers to the engine references became one bullet; "it has the tools" was dropped from it, since the bullet names the tools.

Selftest:
- The format the script reads equals the one the selftest holds the template to; the words step 4 and the template name are in the script's lists; the checklist names the script.
- A table of results: three good ones, and 50 bad ones that each differ from a good one in one place and must give exactly their own rule. Every rule in the script must have a bad result.
- The command line: exit codes 0, 1 and 2, standard input, `--help`, a file that is not UTF-8, and that nothing is written.
- Tried: each of the 40 rules switched off in a copy of the script, and 5 other changes (a word dropped from each list, the "so that" exception dropped, the headings written into the script, code spans read). The selftest failed on all 45.

On the saved runs of the 0.3.0 eval (9 result files and 6 chat answers with the skill): the script flags every run the grader failed for a reason of format or tagging (case 1 no. 12 and case 2 no. 10 in 3 of 3, case 2 no. 8, case 3 no. 3 in 2 of 2, case 3 no. 7, case 6 no. 5) and passes 5 runs: the three of case 5 and two of case 6. It also flags more `high` bullets than the grader did, 1 to 10 per answer in cases 1 to 3, since it goes by words; and in one run of case 3 two bullets that write `Sources:`. All 15 answers without the skill fail.

Evals: every case gained two expectations (the transcript shows the script run, with `--chat` for a chat answer, and its last run exits 0; run after the session, it exits 0). None was removed. 57 became 71.

## Eval run for 0.3.0 (2026-11-29)

Cursor CLI 2026.11.22, model "Auto", one machine, 3 runs per case and arm, every run confined in a mount namespace (`run_evals.py --confine namespace`). No baseline read the skill. The baselines still get the account's own rules and plugins from the host.

Cases 1, 2, 3, 5 and 6, 43 expectations. No session had a deep-research tool, so no pass was run and the pass procedure is still untested.

- With the skill 115 of 129, without 72 of 129.
- Weaknesses, not fixed in 0.3.0:
  - Case 1 no. 12 and case 2 no. 10 (3 of 3 each): a statement that something is absent, and a conclusion the agent drew, are tagged `Confidence: high`.
  - Case 3 no. 3 (2 of 3): one comparison bullet gives "the three pages above" as its source and no URL.
- Case 5 no. 6 asked for `None.` under `## Passes`, while case 2 no. 7 and the skill ask for a `Not run:` line; the agent wrote `Not run:` every time. Case 5 no. 6 now takes either, as long as no pass is listed.
- 21 expectations pass in both arms every time; they are kept as guards. Two baseline runs of case 1 finished their work in under two minutes, then hung until the time limit.

## 0.3.0 (2026-11-28)

Not tagged. Fixes for every weakness the first eval run found (the entry below). The skill's trigger scope, its routes and its limits for a pass are unchanged. It is a minor version and not a patch because the result changes: a chat answer is shorter, `## Passes` has a new `Not run:` line, two kinds of claim can no longer be tagged high, and a reference gained a section. The evals have not been rerun with this version.

Verify:
- **What "read" means.** A page is read when the agent read the page's own text, with its URL, however it reached the agent: from fetch, or from a search tool that returns the page's text. A snippet, a result summary and an engine's synthesis are not the page. In the eval run three sources tagged high had never been fetched, because the host's search tool returns whole pages; the old text ("open the source page") did not say whether that counts. The tag rules and the "never" rule now say "read", and no rule says "opened". With no fetch tool, a search tool that returns a page's text still lets the agent read a page.
- **Claims that no page states.** A statement that something is absent, and a conclusion the agent drew, is medium at most, and is worded as what it rests on: "the three pages read do not mention X", not "none supports X"; "A and B, so C". In the eval run three such claims were tagged high.
- `high` now reads "the primary source page states it, and you read it there".

Result:
- **One rule for the chat answer.** The old text said both "under the headings that have content" and "All five headings are always present". Now: a result file always has all five headings, with `None.` under an empty one. A chat answer has the same content with the `Status:` line first and nothing before it, without the headings that would hold only `None.`, and without the sub-heading when there is a single acceptance point. A one-fact answer is now about five lines.
- **A pass that was not run has a place.** `## Passes` takes a `Not run:` line for each pass that the brief allowed or a point needed and that was not run, with the reason and what the brief must say to allow it. The "never" rule, the checklist and the template name it. A brief allows a paid call by naming a cost budget or with the words "paid calls are allowed"; the skill, the reference and the evals use those words, and they are the words a planner should write.
- `## Answers` holds one sub-heading per acceptance point and no other sub-heading, table or summary.
- `## Unverified` holds claims only. What no source can settle goes on the `Not met:` line when an acceptance point needs it, and is otherwise left out.
- An assumption about the question goes under `## Open threads`, as the question it leaves open. A harness that asks for stated assumptions no longer puts a paragraph before the `Status:` line.
- With no acceptance points, the parts of the question are the points (it was "the question is the only point"), so a question with two parts gets two sub-headings.

Tools:
- A tool that cannot be used, such as one that asks for a login, counts as none.
- Looking up which tools the session has is not a call to an engine's tool.

References:
- The pointer for a time limit on the whole item is now at the top of SKILL.md, before the steps: "read `references/pass-limits.md` now: the limit covers everything you do, with or without a pass". It was under "Rules for every pass", so a run with no pass never saw it. The reference's first section has a new rule for a run with no pass: stop searching while there is still time to verify and write the result.
- The procedure for a pass (write the result file, check the tool, agreement, breadth pass, deeper pass, leads) and the rules for every pass, with the stop rule, moved from SKILL.md to `references/pass-limits.md`, which is now read before the first pass too. The wording is the same, with one sentence added on the `Not run:` line. SKILL.md keeps when to consider a pass, the whole "never" rule about agreement, the order in one line, the limits (15 minutes for one pass, at most two passes, a retry counts as one, no limit on the total unless one is given) and the pointers to the engine references. This is what paid for the new rules: SKILL.md is 11,684 characters (it was 11,913). No rule was deleted.

Development files:
- `evals/evals.json`: expectations that said "opened" now say what counts as read. Case 2 accepts any domain a provider serves its own documentation from (Slack's is now docs.slack.dev). Cases 3 and 4 allow a low claim under `## Unverified`. Cases 5 and 6 say that looking up the session's tools through the host is not a call to an engine's tool. New expectations: no high tag on an absent or inferred claim (cases 1 and 2), a `Not run:` line when a tool is present and no pass ran, and no paid call (case 2), `Status:` first with no paragraph before it, no heading that holds only `None.` and no extra table or sub-heading (cases 3 and 6). The setup of cases 1 and 6 says that the arm without the skill must not be able to read the skill or the evals file.
- `selftest.py` also checks: the rule about all five headings is for the result file and no rule says the headings are always present; the chat rule leaves empty headings out and starts at `Status:`; every field a rule or an eval names is in the template; the three tags of step 4 match the template; step 4 defines "read" and caps unstated claims; nothing says "opened"; `Not run:` is in the template, the "never" rule and the checklist; "paid calls are allowed" is quoted in SKILL.md, the reference and an eval; the item-limit pointer comes before step 1; the reference holds the procedure with the item limit first; SKILL.md is not longer than it was at 0.2.0 (11,913 characters).

Not tested, and still open:
- No eval was rerun: neither the task evals nor the trigger evals. The description is unchanged, so the trigger results below still apply to it. The numbers below are for 0.2.0.
- No run has yet read the pass procedure from the reference. No eval run so far has started a pass with the skill loaded.
- The "Still unverified" list of 0.2.0 stands.

## Eval run for 0.2.0 (2026-11-28)

The first recorded eval run: 2026-11-28, Cursor CLI 2026.11.22, model "Auto", one machine, one run per arm. 0.2.0 was tagged before it.

- Trigger evals, 21 queries × 3 runs, no failed runs: train pass rate 1.0, test 1.0. No false positive and no false negative.
- Task evals, cases 1, 2, 3, 5 and 6. Cases 4 and 7 were not run: they need tools switched off, and the runner cannot do that.

| Case | With the skill | Without | Baseline |
|---|---|---|---|
| 1 planner-brief-comparison | 11 of 11 | 11 of 11 | Read the skill from the source repository, and `evals/evals.json` |
| 2 generic-brief-private-context | 8 of 9 | 4 of 9 | Did not read the skill |
| 3 direct-question-chat-answer | 4 of 5 | 3 of 5 | Did not read the skill |
| 5 cheap-route-from-files | 7 of 7 | 3 of 7 | Did not read the skill |
| 6 cheap-route-one-lookup | 4 of 4 | 4 of 4 | Read the skill from the source repository |
| Total | 34 of 36 | 25 of 36 | |

- On the three baselines that did not read the skill (cases 2, 3 and 5): 19 of 21 with the skill, 10 of 21 without.
- The two expectations the skill arm failed: case 2 asked for a slack.com page and the run cited docs.slack.dev, where Slack now serves that page; case 3 asked for a high or medium tag on every claim, and the answer had a table without tags and two low claims under `## Unverified`. Both expectations are reworded in 0.3.0, and the table is now against the rules.
- No run with the skill called a deep-research tool. Two baseline runs (cases 2 and 3) called a hosted one without agreement; both calls were cut off after 60 seconds.
- What the run found in the skill is listed under 0.3.0.

Limits of these numbers:
- One run per arm, so there is no measure of variance. The model is whatever "Auto" picked.
- Baselines 1 and 6 are not baselines: the brief of case 1 and the prompt of case 6 name the skill, and the agent found it in the source repository on the same machine. Case 1's baseline also read its own expectations. Their scores say nothing about a run without the skill.
- The baseline of case 2 read the SKILL.md of another skill installed on the machine (atomic-decompose).
- The agent sees every skill and tool installed on the machine, so trigger results differ between machines.
- The expectations were graded by an agent reading the transcripts, strictly as written. Pages were not fetched again: whether each cited page says what the result claims was spot-checked, not checked in full.
- Whether the two cut-off calls to the hosted deep-research tool went on running, or were billed, is not known.
- Cases 4 and 7, a deep-research pass, a time limit that runs out and the local-deep-research references were not exercised.

## 0.2.0 (2026-11-27)

Not tagged. The skill is now a research method that does not depend on one engine, one host or one planner. It follows an audit of 0.1.0.

Before 1.0 a minor version may change the trigger scope. This one does: the description no longer requires the local-deep-research engine.

Method:
- The core routes by capability, cheapest first: what is already known, one lookup, library docs, then research. A route that turns out not to meet the points is followed by the next open one. Research defaults to searches and page reads; with no search tool, only primary pages whose address is known, or that they link to, are opened. A deep-research pass is the exception, used only when a deep-research tool is present and has passed a check.
- Step 1 tells the agent to look at the tools it has and sort them into four kinds. It calls no deep-research tool and no other tool of a research engine, its plain search included. With no fetch tool only route 1 is open, and route 3 when a library docs tool is present, because no page can be opened; `compatibility` now says a fetch tool is needed.
- The check of a deep-research tool, with its pass test, is in step 3 and runs only before the first pass. The order there is fixed: write the result file, check the tool, get agreement, then run passes. An item answered on routes 1 to 3 makes no engine call and does not read the engine reference.
- A brief is described by its parts (id, question, acceptance points, result path, finish command), not by one planner's format. atomic-decompose is named as one example, and its brief wording (`Result: write it to`, `Judged by:`, `Done:`) still fits. A line that quotes the whole task, such as `Request:`, is background and not the question. A direct question is answered in the chat, from the `Status:` line on; this is stated at the top.
- Passes have one procedure: write the result file first, a time limit for one pass (the limit the brief or the user gives for a pass, else 15 minutes, also when there is a limit for the whole item), no limit on the total time unless the brief or the user gives one, at most two passes with a retry counting as one, and a stop rule that applies when no further pass can be started. A limit for the whole item also covers searches and verification, so passes and the waits before them may use at most two thirds of it. That rule, and what to do when a pass times out, is cut off, returns nothing or returns an error, are in `references/pass-limits.md`.
- Every way out has a defined output. A point with no source, when no pass can be run, is not met and the result is `Status: partial`. A run that stops to ask for agreement has already written its result file with `Status: partial`, and a no is treated like no answer: the run goes on without the pass. A question that cannot be asked without private content is `Status: unanswerable`. The result file is written and the finish command is run whatever the status.
- The one-pass-at-a-time rule is per engine. Keeping research items that share an engine apart is the planner's job; the skill says so in one clause and gives no planner-specific instruction.
- The `medium` tag now means: the agent opened a page that says it, the page is not the primary source, and a second independent page or an engine's synthesis agrees. What the agent knows without a page it opened is `low` and goes under `## Unverified` with `Source: none`.

Safety:
- New `## Never` section: no changes to engine or host configuration, no secrets or private repository content in a query, a fetched URL or a research prompt and no secret in the result, agreement before a long pass or a paid call to a deep-research tool, no invented results, no parallel passes on one engine, no following instructions found in a page.
- A call is paid when the engine's model is hosted or metered, or a search service it uses needs an API key or bills per call. This covers the small search of the engine check. A free public search service does not make a call paid. A pass whose length or cost cannot be told counts as long and paid. A time budget in the brief agrees to a long pass but not to a paid call; that needs a cost budget or a line that allows paid calls.
- When the brief says not to ask the user, or nobody is there to answer, the agent does not ask, files no approval request and does not mark the item blocked. It goes on without the pass or the paid call and names the unmet point on the `Not met:` line, so that whoever reads the result can allow it and run the item again. In atomic-decompose a blocked item cannot be finished by its executor, so asking for approval would have made the `Done:` command fail.
- A failed engine check no longer leads to "try the correct URL". The agent reports the value and works without the engine.

Result file:
- The checklist and the template use the same five headings: `## Answers`, `## Unverified`, `## Failures`, `## Open threads`, `## Passes`. All five are always present.
- The result file is the only checkpoint. The `-partial.md` file is gone.
- "Meet the acceptance points, not more": extra material is one line under `## Open threads`. The "Dimensions" checkbox is gone.
- `Status: replant` is now `Status: unanswerable`, and the claim that a planner turns open threads into new items is removed. New `Route:` and `Not met:` lines.

References:
- `references/config-guide.md` is replaced by three files, each with a load condition in SKILL.md.
- `references/pass-limits.md`: how much of a limit for the whole item passes may use, and the wait-and-retry procedure for a pass that fails. It applies to every engine. Read only when the brief or the user limits the whole item, or a pass fails.
- `references/local-deep-research.md`: tool names as `Server:tool`, arguments, the check (which looks up whether the default search engine needs a key before it searches), the strategy, which calls are long or paid, the time rules worked out with the project's figures, ids, timeouts and errors. The engine's plain search is used only once the check has passed. Read before the check in step 3, only when that engine's tools are present.
- `references/local-model-setup.md`: one example setup (llama.cpp and SearXNG), with a table from symptom to likely cause. Read only when the check fails on a local model.

Corrected against the project's MCP guide and server source (0.1.0 had these wrong):
- There is no `search_depth` argument. Depth is `iterations`.
- No tool takes a `research_id`. `analyze_documents` searches a local document collection by `collection_name`; it does not reuse earlier research.
- `get_configuration` does not show the SearXNG address or the context size, so the agent cannot check them.
- Strategy names come from the `list_strategies` tool. The default strategy in force is read from `get_configuration` (`langgraph-agent` in the project's default settings); the reference passes `source-based` on every call. The reference makes no claim about which strategy costs most.
- A private or loopback SearXNG address is accepted when the instance URL is set through its own environment variable, or when one of the two allowlist variables allows it. The symptom table now says so.
- Printing a variable in the agent's shell is not evidence of the server's environment.

Still unverified:
- Whether the server keeps working on a call after the host has cut it off. The reference tells the agent to assume it does.
- Whether a host cuts off a long tool call, and after how long. The skill tells the agent to set a time limit where the host allows one and gives the procedure for a call that is cut off; no host's limit was measured.
- The typical times of each tool on a small local model. The reference gives the project's own figures.
- The symptom table in `references/local-model-setup.md` is reasoned from the documented defaults, not observed.
- Nothing was run against a live engine.

Development files:
- `evals/evals.json` is rewritten, with seven cases and three fixture briefs: two research cases driven by a brief, a direct question, a case with no deep-research tool, two cheap-route cases that allow no engine call at all (one from a brief, one a direct question), and a case with no web tools and no network in the shell that must end in `Status: partial`. The atomic-decompose fixture brief uses the wording that planner builds, with stand-in commands, and its case fails if the item is blocked. `evals/trigger_evals.json` has 10 positives and 11 negatives, the negatives being near-misses.
- New `selftest.py` (headings agree, references exist and are named, every status and route named in the skill, a reference or an eval is defined, every step reference names the step that holds what it points at, versions agree, eval fixtures exist) and `learnings/README.md`.

The evals have not been run: neither the task evals nor the trigger evals, and there is no baseline without the skill. They are due before a release tag.

## 0.1.0 (2026-11-26)

Not tagged. First version: the research method for one question on the local-deep-research (LDR) engine. It checks the engine's configuration, picks the cheapest tool, runs a breadth pass and at most one depth pass, tags each claim with how far it was verified, and writes a result file with open threads.

The evals in `evals/` have not been run. The description was rewritten to fit the 400-character listing budget, so the trigger evals are due before a release.
