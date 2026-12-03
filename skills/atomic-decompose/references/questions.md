# Questions

Read this before you write a question into the plan. It has the form, the types (`scope`, `user_only`, `confirm`, `approval`), when a request has none, and what no question may offer.

## The form

In the plan file, `questions` is a list, and an item names the questions it waits for in `needs`:

```json
"questions": [{"type": "scope", "text": "How many retries before the client gives up?", "default": "3"}],
"items": [{"title": "Client: retry", "needs": ["Q1"], "...": "..."}]
```

Questions are numbered Q1, Q2 and so on, in the order of the list. Each has the `default` you would act on.

## The types

- `scope`: audience, depth and criteria.
- `user_only`: names, budgets, owners, contacts, dates and thresholds. A fact the result must hold that neither the request nor a file gives is one of these: ask it, and never leave it out of the result or make it up. Two settings in the configuration with no owner in the owners file are two `user_only` questions, not two missing lines. Its `default` is your guess, and the question says so. When nothing in the workspace supports a value (a fee, a price or a limit that somebody has to decide), do not make one up: the default is what you do without the value, such as "leave the fee out and report it as missing".
- `confirm`: a fact you found that the user should know, with the evidence as `because`.
- `approval`: a step that deletes something or cannot be undone. Only the user's reply answers it.

Put each question's id in the `needs` of the items it changes.

## What a question may not offer

- **A way to make a wrong check pass.** When a test or a golden file expects a wrong value and you may not change it, no question and no default may propose to special-case the value, change code that is right or weaken a test. Ask as a `confirm` question whether to leave that check failing and report it, with that as the default, and plan no item whose goal is to make it pass.
- **A detail of how.** A request that says what to do ("everywhere", "all") has none: a detail of how is yours to settle.

## The answer on record

`ad answer --text` takes the user's own words and nothing of yours. Add `--source user` when the words are the user's: the command the script prints for a question round has it. An answer to a `user_only` question recorded without it is taken for a value you chose yourself: it is stored as a guess (`default_unconfirmed`, with `guess`), the report lists it as not confirmed, and it clears no stop. So when the user did not give the value, do not invent one: answer with the default, which says what to do without it. A reply that decides nothing ("no preference", "use your judgement") is recorded as it is; you then act on the default. It never allows a changed check, or code changed to make a check pass.
