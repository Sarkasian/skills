# Skills

Agent skills in the [Agent Skills](https://agentskills.io/specification) layout: each folder under `skills/` is one self-contained skill and is exactly what gets installed. Development files (tests, evals, build logs) live under `dev/<skill>/` and are never installed.

| Skill | What it does |
| --- | --- |
| [`atomic-decompose`](skills/atomic-decompose/SKILL.md) | Plans a substantial task as small work items, asks every question it needs from you once with a default, then works to completion from saved state: small jobs in the main session, independent parts by sub-agents in parallel. |
| [`authoring-agent-skills`](skills/authoring-agent-skills/SKILL.md) | Designs, scaffolds, lints and evaluates agent skills and plugins: picks skill, MCP server, hook or rule, writes evals first, and checks the result with bundled scripts. |
| [`deep-research-run`](skills/deep-research-run/SKILL.md) | Answers one research question with sources: takes the cheapest route that can answer it, reads primary sources, tags each claim by how far it was checked and lists open questions. Uses a deep-research tool when the host has one and plain search and page reads when it does not. Works on a brief from any planner, such as an `atomic-decompose` research item, or on a direct question. |

## Install

The commands below install `atomic-decompose`; put another skill's name in its place to install that one.

With [`npx skills`](https://github.com/vercel-labs/skills) (Node 22.20+). This installs for all your projects into Cursor, Claude Code and Codex:

```bash
npx skills add <owner>/<repo> --skill atomic-decompose -g -a cursor -a claude-code -a codex
```

With [`gh skill`](https://cli.github.com/manual/gh_skill_install) (GitHub CLI 2.90+, preview):

```bash
gh skill install <owner>/<repo> atomic-decompose --scope user
```

By hand: copy `skills/atomic-decompose/` to `~/.agents/skills/` (read by Cursor, Codex and Zoo Code) and symlink `~/.claude/skills/atomic-decompose` to it (Claude Code). Install it in one location only, or a host that reads several folders may load it twice.

Pin a release with `#<tag>` (`npx skills`) or `@<tag>` (`gh skill`). `atomic-decompose`, `authoring-agent-skills` and `deep-research-run` run local Python scripts, so read a skill before installing it (`gh skill preview`).

## atomic-decompose

The skill runs a local Python script that edits your workspace files and makes one git commit per work item on your current branch.

Requirements: `python3`, plus `git` and a workspace inside a git repository when a work item changes workspace files. The skill writes task state to `<workspace>/.atomic-decompose/<task-id>/`; the `.atomic-decompose/` folder holds its own `.gitignore`, so it never shows in `git status`. Parallel work runs in git worktrees inside the task folder, on `ad/<task-id>/` branches. Both are removed once the work has landed on your branch, except the branch of an attempt that clashed and was redone: it is kept, and the final summary lists it in `branches_left`. Without git there are no commits, a failed item's files are not restored, and changes outside an item's files are not detected. Not tested on Windows.

Parts that share no file are worked on at the same time, at most `max_parallel` of them (an integer from 1 to 64). A task takes the first of these that is set when it starts:

1. `--max-parallel N` on the `start` command;
2. `max_parallel` in the plan file;
3. the `AD_MAX_PARALLEL` environment variable;
4. `{"max_parallel": N}` in your user config file, `~/.config/atomic-decompose/config.json` (under `$XDG_CONFIG_HOME` if you set it; `%APPDATA%\atomic-decompose\config.json` on Windows);
5. `{"max_parallel": N}` in `.atomic-decompose.json` at the top of the repository;
6. the default, 4.

`python3 <skill folder>/scripts/decompose.py doctor --root <workspace>` prints the value a task there would get and which setting it comes from. `tune --max-parallel N --task <task folder>` changes it for a task that has already started.

## authoring-agent-skills

Requirements: `python3`, standard library only. Its scripts write only where you point them: `scaffold.py` creates the new skill under `--dest` (and refuses to overwrite without `--force`), `lint_skill.py`, `score_trigger_evals.py` and `config_check.py` read files and print JSON.

The skill holds principles, not host-specific facts such as frontmatter keys, folder paths or CLI commands. It tells the agent to look those up in each host's current documentation, from the list in `references/sources.md`.

## deep-research-run

The skill has one script, `scripts/check_result.py`, which the agent runs on its result before it reports: it reads the result and prints what breaks the format, writes nothing and uses only the standard library (Python 3.9 or later). It needs a page fetch tool, and a web search tool for anything beyond known URLs. A deep-research tool is optional; with the [local-deep-research](https://github.com/LearningCircuit/local-deep-research) MCP server, `references/local-deep-research.md` gives its tools and `references/local-model-setup.md` describes one example setup on a local model. `references/pass-limits.md` has the rules for a time limit on the whole item, the procedure and rules for a deep-research pass, and what to do when a pass fails. `references/dead-ends.md` says what to do with no search tool or no tool that returns a page's text, and when a question cannot be answered. The skill sends search queries and research prompts to whatever search service and model the host or engine is configured with, and it never changes that configuration.

## Develop

```bash
python3 dev/atomic-decompose/selftest.py          # runnable check, standard library only
python3 dev/authoring-agent-skills/selftest.py    # runnable check, standard library only
python3 dev/deep-research-run/selftest.py         # runnable check, standard library only
python3 skills/authoring-agent-skills/scripts/lint_skill.py skills/<skill> --portable --evals-dir dev/<skill>/evals
```

`.github/workflows/check.yml` runs all of them on every pull request and on `main`. A lint error fails the run; lint warnings are printed.

Agent evals for `authoring-agent-skills` are run by hand, not in CI. They need the Cursor CLI (`cursor-agent`), logged in:

```bash
python3 dev/authoring-agent-skills/run_evals.py trigger --skill skills/authoring-agent-skills --out runs.jsonl
python3 skills/authoring-agent-skills/scripts/score_trigger_evals.py runs.jsonl
python3 dev/authoring-agent-skills/run_evals.py task --skill skills/authoring-agent-skills --out-dir <dir>
```

Both modes confine the agent (`--confine`, default `auto`). On Linux where user namespaces are allowed, it runs in a mount namespace in which your home folder, the temp folder, this repository, the evals and `<dir>` are empty, with a home folder of its own. Elsewhere only `~` is redirected to a fresh folder and absolute paths still work, so run it where that is acceptable. `--keep <path>` names what the agent still needs; for `cursor-agent` its login folder and install folder are kept by default. `trigger` installs the skill in each run's own home; with `--confine none` it installs it at `~/.agents/skills/<name>/` for the length of the command and removes it afterwards. `task` runs every case without the skill first and then with it, `--runs N` times each (default 1), each run in its own temporary folder, and moves each workspace and transcript to `<dir>/<id>-<arm>/` (`<id>-<arm>-r<n>/` when N is over 1) for you to grade against `evals.json`. The summary lists the paths each run named outside its workspace (`outside_paths`) and marks a baseline that named the skill, the eval files or another run (`baseline_contaminated`); read them before you trust a baseline. Record the results in the skill's changelog.

A case that needs the user's answers is answered by the runner. Give the case `scripted_answers` (a list of `{"fact", "answer"}`), a `fallback_reply` and, where needed, `follow_ups`; a case meant to run with nobody there gets `"unattended": true`. When the agent ends a turn, the runner reads the open questions from the skill's own state through `dev/<skill>/reply_hook.py` (a function `open_questions(workspace)`). The same file may have `due(workspace)`, which returns for each `after` value whether its moment has come (`{"result": true}` while a result waits for the user's verdict): such a follow-up goes first, and one whose moment has not come goes last, marked `follow_up_not_due`. The runner replies in the same chat (`--resume-args`, default `--resume {session_id}`) and repeats, up to `--max-replies` times (default 3; `0` switches replies off and every prompt gets the non-interactive note, as before). Where there is no state to read, `--user-model <model>` lets a second, cheap model play the user from the scripted answers alone; its usage is reported apart. Every reply and its source is in the run's transcript and `result.md`. A run of a case whose `setup` is text has `setup_note_not_applied` in its summary row. `--arm with` or `--arm without` runs one arm only, for a rerun where the other arm's saved runs still hold.

Release: bump `metadata.version` in the skill's `SKILL.md`, add an entry to `dev/<skill>/CHANGELOG.md`, and tag `<skill>-v<version>`.

Eval fixture skills are stored as `SKILL.fixture.md`, so that installers don't offer them as real skills:

- `dev/atomic-decompose/evals/files/fixture-skills/csv-profile/`. The evaluator copies it into the case workspace as `.agents/skills/csv-profile/SKILL.md`, with a `.claude/skills/csv-profile` symlink to it.
- `dev/authoring-agent-skills/evals/files/fixture-skills/changelog-writer/`. Copy the folder into the case workspace as `.agents/skills/changelog-writer/` and rename the file to `SKILL.md`. Its defects are planted: eval 3 checks that a review finds them.
- `dev/authoring-agent-skills/evals/files/fixture-skills/notes-keeper/`. Copy it the same way. It sits at its own 20-line cap (`scripts/check_size.py`): eval 6 checks that a change is made without cutting rules or raising the cap.
