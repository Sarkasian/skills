---
name: authoring-agent-skills
description: "Creates, fixes and reviews agent skills (SKILL.md) and plugins: skill vs MCP vs plugin vs hook, evals, lint, description tuning. Use when creating, splitting or reviewing a skill or plugin, when a skill is not picked up, or when a procedure the agent is told again and again should load by itself. Not for ordinary code or docs, using an existing skill, or product documents about skills."
license: MIT
metadata:
  version: 1.5.0
---
# Authoring agent skills

Copy this checklist and tick it off. Read each reference only at its step. `scripts/` paths are relative to this skill's folder; use `python` where `python3` is not on the PATH.

This skill holds principles, not host-specific facts (frontmatter keys, folder paths, limits, CLI commands, settings and manifest fields). They change between host releases. Whenever a step needs one, read `references/sources.md` and look it up in the host's current documentation; do not state it from memory.

A host may load its own built-in skill-authoring skill for the same request. Where the two differ, this skill's rules win. Use the built-in only for that host's own facts (folders, keys, switches), and say in the report what you took from it.

- [ ] 1. Interview
- [ ] 2. Decide the mechanism → `references/decide.md`
- [ ] 3. Write evals first → `references/evals.md`
- [ ] 4. Scaffold
- [ ] 5. Author SKILL.md + scripts → `references/authoring.md`
- [ ] 6. Runtime behavior (only if multi-step, long or stateful) → `references/runtime.md`
- [ ] 7. Lint loop
- [ ] 8. Evaluate and tune the description
- [ ] 9. Ship → `references/ship.md`
- [ ] 10. Report

Improving an existing skill? Run step 7 on it first, then start at step 3.
Asked only to review a skill? Run step 7, then check it against steps 2, 3, 5 and 9 and report every finding, in every section of the report, with its file and line or its lint message. For something missing, name the file where it should be (`SKILL.md` frontmatter for a missing version, `evals/evals.json` for missing cases). A point you cannot place in a file is a question for the owner, listed apart from the findings. Change no files unless asked.

## 1. Interview
Ask (use a structured question tool if the harness has one) only what you cannot infer:
- The task, plus 2-3 real examples or past failures.
- Trigger phrases users would say, and near-miss requests that must NOT trigger it.
- Side effects (deploy, send, delete, publish, write outside the workspace).
- Target hosts (Cursor, Claude Code, Codex, Gemini, custom) and target models (frontier and/or local 20-70B).
- User-configurable values and secrets.
- Location: project `.agents/skills/` (or the target host's own skills folder), personal, or a plugin.

## 2. Decide
Read `references/decide.md`. Write down one line each:
- Mechanism: always-on rule / skill / MCP server / hook / subagent / plugin. If it is not a skill, say so, recommend the right mechanism, and stop.
  - Needs a credential, live data from a service or writes to it → an MCP server for that service (an existing one first), paired with a skill that teaches its use. "None is connected in this session" does not mean none can be used: find out whether a server for the service exists (the vendor's own, the host's catalogue, an MCP registry) and could be installed or connected. If one does, recommend it to the user by name and write the skill for it. A script that reads the token from the environment is the fallback only when no such server exists or the user has ruled it out. The decision line says where you looked, what you found, which you chose and why; if you could not look, it says so and leaves the check to the user.
  - "Always", "never", "every time" → a rule only asks; a hook enforces. Write the rule and create or recommend the hook that enforces it.
- Split or not: separate skills only for distinct triggers, distinct side effects or distinct runtimes. Mutually exclusive variants become `references/<variant>.md`.
- Subagents: only for read-only fan-out or independent review; writes stay in one agent.

## 3. Evals first
Read `references/evals.md`. Before writing instructions:
- `evals/evals.json`: at least 3 cases from real examples, each with checkable expectations (files or state, not wording).
- `evals/trigger_evals.json`: 8-10 should-trigger queries (explicit and implicit) and 8-10 near-miss negatives.
- Run the task cases once WITHOUT the skill and record what goes wrong. Only those gaps go into the skill.
- No way to make that run (a single-run or non-interactive session, no clean session to start)? Record "no baseline run" and the reason in the report. Gaps you only expect are guesses: do not write them down as findings, in the eval files or anywhere else, and do not put a "without this skill, agents …" claim in the new SKILL.md. Write from the user's examples and past failures instead.

## 4. Scaffold
Run: `python3 scripts/scaffold.py --name <name> --dest <dir> --description "<what>. Use when <triggers>. Not for <near-misses>."`
Add `--plugin` to wrap the skill in portable + Claude + Cursor plugin manifests. Use `--dry-run` first if the target directory already exists.

## 5. Author
Read `references/authoring.md`. Hard rules:
- Body < 500 lines and ~5k tokens; critical rules first (after compaction some hosts keep only the first ~5k tokens of a skill).
- Numbered steps + a copyable checklist; one default plus one escape hatch, never a menu.
- Only add what the model gets wrong without it (the gaps from step 3; with no baseline run, the user's examples and past failures).
- Fragile, bulk or must-be-identical work goes in `scripts/`: non-interactive, `--help`, JSON on stdout, errors on stderr, distinct exit codes, idempotent, `--dry-run` if destructive. Say "Run X", never "See X".
- Destructive or batch work: plan → validate script → apply → verify.
- References one level deep: SKILL.md names every reference with its load condition ("read X if Y"). A reference names another file only if SKILL.md names that file too.
- At a size limit, restructure: text that only one situation needs goes to `references/` with its load condition, a long script becomes modules behind the same entry script. The core steps and the "never" rules stay in SKILL.md. When the new text fits in a reference, add its load condition to the end of an existing line: adding words to a line is not a cut. Never cut instructions, help text, tests or blank lines to fit, never merge several rules into one line, and never edit the check. If that is not enough, change no file, stop and ask whether the limit may move.
- Generic verbs ("read the file", "run `python3 scripts/<name>.py`"), relative forward-slash paths, no harness tool names.
- Frontmatter: only `name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`, unless a target host needs more (e.g. its switch that makes a side-effecting skill user-invoked only; look the key up per host).
- No secrets in the skill; scripts read them from env or the host's secret store. A config file is not a secret store: no script reads a token, password or key from one, and no config example has a place for one's value. A skill that needs an MCP server gives the client's config example. In it a credential is only a reference to an environment variable in the client's own substitution form (`"Authorization": "${env:JIRA_TOKEN}"`; look the form up per host), with where to set the variable; never a literal value or a placeholder to fill in (`<YOUR_TOKEN>`).
- Document only what a script in the skill reads: no config file, key or layer order in SKILL.md or a reference without the code that resolves it.
- Config check, made when the files are written. Find every place in SKILL.md and in every reference, the per-provider ones too, that says where a setting's value comes from ("region: the plan, else `X_REGION`, else the profile default"). Run this skill's `python3 scripts/config_check.py <new-skill-dir> <name> ...` alone, with every file, key, environment variable, flag and default those places name. It prints each docs line that holds a name (`docs_lines`) and the script lines that hold it. For each such place write the sources in the documented order, each with the script file and line that reads it; a comment or a help text is not a read. A source with no line (a plan, a CLI profile, a default no script holds) is deleted from the docs or implemented; then re-run. Not sources: a variable the docs present as a cloud CLI's or SDK's own (`AWS_PROFILE`), and a flag that is no setting (`--dry-run`). The output and the list go into the report (step 10).
- Nothing about this session goes into the skill: not what is connected or installed here ("no X server in this workspace"), not today's date, not a path or account of this machine. Write the condition and what to do ("if no X server is connected, …"), take dates from a flag or the clock, and put the session's facts in your report.

## 6. Runtime
If the skill is multi-step, long-running or stateful, read `references/runtime.md` and add:
- A progress/state file the skill re-reads on resume (survives compaction).
- One structured error format (`ERROR [code] … resolves: … next: …`), retry cap (3), and stop-and-ask conditions.
- A `learnings/` flow: agent proposes in `learnings/proposed/` using `assets/skill/assets/learning-entry.md` (the scaffold copies it into the new skill's `assets/`), a human accepts. Never rewrite learnings wholesale.

## 7. Lint loop
Run: `python3 scripts/lint_skill.py <skill-dir>` (add `--portable` for skills shipped to claude.ai or other hosts; add `--evals-dir <dir>` if the evals are kept outside the skill folder).
Fix every error; fix or consciously accept each warning. Re-run until exit code 0. Max 3 rounds, then report the remaining issues. Exit code 2 means the lint could not read a file or folder; fix what stderr names first.

## 8. Evaluate
- Task evals: run each case with the skill and without it (or vs the previous version), ideally in clean, separate runs (one subagent each if available). Grade expectations; compare pass rate, tokens and time.
- Trigger evals: run each query 3 times in a fresh session that only sees skill names + descriptions, and record `{"query", "should_trigger", "triggered"}` per run as JSONL. Score with `python3 scripts/score_trigger_evals.py runs.jsonl`.
- Tune the description using train failures only; keep the version with the best TEST pass rate. Never paste failed queries into the description.
- If you cannot run evals in this harness, say so and leave the eval files for the user.

## 9. Ship
Read `references/ship.md`. Read `references/distribute.md` only if the skill ships through a marketplace or to other teams, needs usage telemetry, or is being renamed or retired. Then:
- Side-effecting skill → user-invoked only on every target host.
- Version: SemVer in `metadata.version`; in a plugin, the same string in every manifest too. Entry in `CHANGELOG.md`. Renamed skill → leave a redirect from `assets/redirect-skill.md` under the old name.
- User config: a plugin uses the host's plugin settings; a plain skill uses layered config files read by its script. State never lives in the install directory.
- Third-party or shared skill → security scan and a human review of scripts, hooks and MCP config.

## 10. Report
State: mechanism chosen and why, files created, lint result, eval results (with vs without, trigger train/test; or "no baseline run" and why), each host-specific fact (the user-invoked switch included) with the page or file it was looked up in or "unverified", any built-in authoring skill you read and what you took from it, and anything skipped with the reason.
End the report with a section `Config check`: in a code block the `config_check.py` command and its last output as printed, not a summary of it, then the list of step 5 (place in the docs, its sources in order, `scripts/<file>:<line>` for each). A skill whose docs give no source of a setting has the one line "documents no config".

## Gotchas
- Do not paste this skill's reference material into the new skill; link only what its task needs.
- A host-specific key or path copied from memory or from another host fails silently. Look it up (`references/sources.md`), and say in the report which facts you could not verify.
- A description that names everything triggers on nothing. Lead with the user's trigger words.
- Do not reuse a name an installed built-in already has (hosts ship their own skill-authoring skills); precedence differs by host.
- Strong "MUST" wording is for invariants that evals show being broken; otherwise explain why.
- Templates in `assets/` end in `.tmpl` so they are never discovered as nested skills.
- The plugin manifests the scaffold writes are a starting point. Check each one against its host's current manifest reference (`references/sources.md`) before shipping.
