# Agents

Rules for how agents should interact with this repository.

## Before pushing to `main`

**Always run the CI checks locally first.** If they fail locally, they fail on push.

```bash
# Selftests
for t in dev/*/selftest.py; do python3 "$t"; done

# Lint every skill
for s in skills/*/; do
  name=$(basename "$s")
  python3 skills/authoring-agent-skills/scripts/lint_skill.py "$s" --portable \
    --evals-dir "dev/$name/evals"
done
```

The `check.yml` workflow runs exactly these commands. If they pass here, they pass on push.

## Pushing code

**All code must be pushed on a branch in a PR**, unless the user explicitly says otherwise. Never push directly to `main` — the CI only runs on PRs and pushes, so pushing to `main` from a branch lets the CI catch regressions before they merge.

```bash
# Correct: branch → PR
git checkout -b my-change
# ... make changes ...
git push origin my-change
# Open PR, wait for CI to pass, merge

# Wrong: direct push
git push origin main
```

Direct pushes bypass the PR review process and can land CI failures on `main` if checks aren't run locally first.

## Purpose of a skill

Each skill has one purpose, set by its owner. Where a skill has `dev/<skill>/PRINCIPLES.md`, read it before changing the skill.

- Never replace, demote or put behind a flag what a skill does by default. If an eval result seems to call for that, stop and ask the user, in plain words: "this would change what the skill is for".
- An eval score is not a reason to break a tenet. When a model cannot follow the skill's method, make the method easier to follow; do not swap the method.
- Before a paid eval run, tell the user the model, the number of runs and what the result will decide. Confirm that a stand-in model matches the user's target from published figures before the first run, not after.
- Tune on one set of cases and judge on another that the tuning never saw. Run the unseen set before the second round of changes, not after the tenth.
- After two rounds without a gain on unseen cases, stop and report instead of starting a third.

## Size limits

`dev/atomic-decompose/selftest.py` caps the size of that skill's `SKILL.md`, because the agent loads that file on every run. The cap is not a number to squeeze under. Scripts have no line cap: the agent runs them and does not load them.

- `SKILL.md` at its cap: move text that only one situation needs to `references/`, with a line that says when to read it.
- If that is not enough: stop and ask. Raising the cap needs the user's agreement and the reason in the selftest comment.
- Never delete instructions, argument help, tests, sentences in the docs or blank lines to fit, and never edit a check or a document so that a check passes.

`skills/authoring-agent-skills/references/authoring.md` has the general rule ("When a file reaches its size limit").
