# Read-only items and research items

Read this when the plan has a read-only item (research, a comparison).

A read-only item has no `files`. Give it `check`: the points you will judge its result by.

For a research item: read-only items run at the same time, so chain research items that share one local research engine with `depends`. If an item may run a long research pass, allow it in its `goal` with a time limit: "A deep-research pass is allowed, up to <N> minutes." That allows a long pass, not a paid one. Add "and paid calls are allowed" only when the user has agreed to the cost; the `deep-research-run` skill looks for those words.
