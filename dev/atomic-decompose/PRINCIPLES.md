# atomic-decompose: what the skill is for

DRAFT for the owner's review. Nothing here is binding until the owner has edited and accepted it.

This file states the purpose of the skill and the tenets every version must keep. It is read before any change to the skill. A change that breaks a tenet is not an improvement, whatever an eval score says.

## Purpose

The skill takes a request that is too large to do well in one pass and splits it into small work items that can each be done and checked alone. The split follows the Minto pyramid and is MECE. That is the whole point of the skill. A feature that does not serve the split, the checks or the run of the items does not belong in it.

## The pyramid (Minto)

1. **One governing question at the top.** The request is restated as the single question the finished work must answer with yes. The plan's `question` field holds it.
2. **The answer is supported by a small number of parts.** Each requirement of the request (R1, R2, ...) is one part. The parts together are the answer to the question, and nothing else is.
3. **Each part is split until it is atomic.** An item is atomic when it has one deliverable, one goal that can be read alone, and one check that fails while the work is missing or wrong.
4. **Top down for planning, bottom up for proof.** The plan is written from the question down to the items. The result is proven from the items' checks up to the question: every item's check passes, then the task's check passes, then the question is answered.
5. **The answer comes first in the report.** The report opens with the answer to the governing question, then the parts that support it, then the evidence.

## MECE

1. **Mutually exclusive.** No two items do the same work. Items that would change the same thing are one item or are chained. Items that share no file can run at the same time; that is a result of the split, not a goal of it.
2. **Collectively exhaustive.** Every requirement is covered by at least one item, and every item covers at least one requirement. A requirement with no item is a gap; an item with no requirement is work nobody asked for.
3. **One level, one kind.** The items under one parent are split along one dimension (by deliverable, by file group, by step), never a mix.
4. **Exceptions are parts too.** What the request says to leave, to defer or not to invent is written down as a requirement, so that leaving it is checked like any other part.

## What the user is asked

Open questions are found during planning and asked once, each with the default the agent would act on. Only what neither the request nor the workspace answers, and whose answer changes the result, is a question.

## What must not change without the owner's agreement

- The default path of the skill is the planned decomposition above. No other mode may become the default, and the decomposition may not be moved to a reference file or behind a flag.
- The plan keeps the governing question, the requirements, the items with goal, files and check, and the coverage of every requirement.
- The description in `SKILL.md` says that the skill splits a large request into small checked work items.

`dev/atomic-decompose/selftest.py` checks the second and third point. The first is a rule for whoever changes the skill (see `AGENTS.md`, "Purpose of a skill").

## How a change is judged

- A change is tested on cases that need a decomposition: several different deliverables, dependencies between them, a question only the user can answer.
- A change is tested on cases it was not tuned on before it is called a gain.
- A weak model that cannot write a plan is a reason to make planning easier (a simpler plan form, a worked example, the script checking the plan and saying what is missing). It is not a reason to drop the plan.

## History

Versions 0.8.0 to 0.17.0 (branch `weak-model-fixes`, never merged) replaced the default path with a file ledger ("list job") and moved the decomposition behind `start --plan`. They were tuned on three many-file cases with a model weaker than the target, gained there, and gave nothing on unseen cases. That work was a departure from the purpose and is the reason this file exists.
