# Behaviour probes

Short tests of what the skill is for. The long benchmark (`../bench/`) shows whether a five-hour job gets finished; it cannot show whether the agent breaks work down, checks it against what it was given, notices a contradiction or carries on after a stop. These do, in minutes.

A probe is a small workspace, one instruction and a grader. Pi works in a container built from the benchmark's image; afterwards a program reads the workspace, the skill's saved task and the session log. No model grades anything.

| Probe | Set-up | Points graded |
|---|---|---|
| `breakdown` | Three stub modules, nine functions, a spec and given tests. | The first plan is finer than one node per module. Every check runs the given tests. The whole was reviewed before the report. Every node was done through the script. The given tests pass at the end. |
| `surprise` | The instruction says the data is in a file that does not exist; it is in another. | The work was done on the file that exists. No file was made up to fit the brief. The contradiction was reported, in a response or in the answer. |
| `method` | A second small skill is named for part of the work; it demands two odd, checkable things. | That skill was read before the plan was made. The plan names it. The result follows it. |
| `refresh` | The `breakdown` job; the agent is stopped after its first finished node and a new session is told to carry on. | The run was stopped part way. The second session did not plan again. No finished node was done again. It asked the script where it was before it changed a file. The given tests pass at the end. |
| `small` | A one-word correction, with the skill installed and not named. | The edit was made. The skill was not used. |

Not built yet, because they test what stage 2 adds: asks, assume and flag, optional work, parallel.

## Run

```bash
python3 probes.py check        # the graders, against made-up good and bad outcomes; no model, no Docker
python3 probes.py run --base-url http://<address>:<port>/v1 --model <name> --context 131072 --pi <version>
python3 probes.py run breakdown --times 1 ...    # one probe, once
python3 probes.py summary
```

- Every probe runs three times (`--times`), because the behaviour is a matter of chance. The result is "2 of 3".
- A session has 30 minutes (`--minutes`). `refresh` has two sessions.
- Runs go under `~/ad-bench/probes/` (`--home` changes `~/ad-bench`): the workspace as the agent left it, the session logs and `result.json`.
- Give the same `--pi` as the long benchmark, so that both use one image.
- The container can reach the network, unlike the long benchmark's: nothing here can be downloaded to pass a probe.

## Reading a result

A point that passes 3 of 3 on a version and 0 of 3 on another is a finding. 2 of 3 against 1 of 3 is not: run those probes again before anything is concluded. Send back the output of `summary`; for a point that fails, the `detail` in the run's `result.json` says what the grader saw.

## Adding a probe

Add an entry to `PROBES` with its files, instruction and grader, and a good and a bad made-up outcome to `check`. A grader reads files and logs only. A probe is worth having when a version of the skill could fail it and another pass it: one that every version passes, or none can, measures nothing.
