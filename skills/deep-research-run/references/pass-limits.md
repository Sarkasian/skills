# Item limits and deep-research passes

Read this when the brief or the user limits the time of the whole item, and before the first deep-research pass. It applies to every engine. With an item limit and no pass, the first section is all you need.

## A limit on the whole item

An item limit covers everything you do: your searches, the engine check, the passes, the waits and step 4.

- **With no pass.** Stop searching while there is still time to verify what you have and write the result. A point that is still open then is not met: write `Status: partial` and name it on the `Not met:` line.
- **The share.** Passes and the waits before them may use at most two thirds of the item limit, and never more than is left of it. The rest is for your searches and step 4. Time your searches took before the first pass does not reduce the share, as long as that much of the limit is still left.
- **One pass.** The limit for one pass does not change: the limit the brief or the user gives for a pass, otherwise 15 minutes.
- **Before each pass or wait.** Start it only if the time you expect it to take fits in what is left of the share.

Example: 30 minutes for the item gives a share of 20. A 5-minute pass leaves 15, so a second pass of up to 15 minutes fits. If your searches had already taken 14 minutes, 16 are left of the limit, so 16 is all the passes may use.

## The procedure for a pass

A pass is long when you expect more than 5 minutes. A call is paid when the engine's model is hosted or metered, not run on the user's machine, or a search service the engine uses needs an API key or bills per call; that includes the small search of the check in 2. If you cannot tell, treat it as long and paid.

Do these in order.

1. With a result path, write the result file, with `Status: partial` and what is verified so far. Create its folder if missing. It is the only checkpoint; write no other file.
2. Check the tool, once: call its configuration or listing tool and run one small search through it, whichever of the two it has. The check passes when each call returns without an error and the search returns at least one result. A tool with neither, such as a research mode built into the host, needs no check. If the check fails, do not repair the tool: quote the error under `## Failures`, and work without it.
3. Run no pass unless the check passed or was not needed, and you have the agreement the "never" rule of SKILL.md asks for. A pass you may not run goes under `## Passes` as `Not run:`, with the reason and what the brief must say to allow it. For a paid call that is the sentence "paid calls are allowed".
4. Run one breadth pass: the tool's quickest mode, with its default settings unless the engine's reference file gives others.
5. Run at most one deeper pass, and only on the single thread an acceptance point still lacks.
6. Treat the output of a pass as leads. Every claim still goes through step 4.

## Rules for every pass

- **One at a time on one engine.** You cannot see other workers; keeping items that share an engine apart is the planner's job. If a pass queues or times out because of them, say so under `## Failures`.
- **Time and count.** A pass may take the limit the brief or the user gives for one, otherwise 15 minutes. At most two passes, and a retry counts as one. The total has no limit unless the brief or the user gives one for the whole item. Where the host lets you set a time limit on a call, set it. Start no pass you expect to run longer than its limit.
- **Stop rule.** When no further pass can be started, close the open acceptance points with search and fetch when about 10 searches can do it, within the item limit if there is one; otherwise write what is verified with `Status: partial` and name the acceptance points that are not met.

## A pass that fails

A pass fails when it times out, is cut off, returns nothing or returns an error. Do these in order.

1. Quote the error under `## Failures`. Do not repeat the same call.
2. If the engine can hand over a finished result later (by an id or a status tool): wait as long as the failed call had run, then ask for the result once. Asking is not a pass.
3. If the engine cannot hand a result over, or asking gave nothing: retry once, smaller, with the quickest mode and a narrower question. The retry is a pass, so one of the two passes must be left.
4. With an item limit, the wait and the retry must fit in what is left of the share. Shorten the wait in 2 to what fits. If the retry in 3 does not fit, do not start it.

With no item limit only the count stops you: a first pass cut off at its 15 minutes may be followed by a retry.

When the retry has failed too, or cannot be started, no further pass can be started: the stop rule above applies.
