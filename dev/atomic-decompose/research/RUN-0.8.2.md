# Run the 0.8.2 comparison (instructions for the agent on the benchmark machine)

You are asked to run three arms of the research benchmark one after another, judge them and write down what came
out. Nobody is there to answer questions: follow this file, and where something fails do what "When something
fails" says. Read `README.md` in this folder first for what the benchmark is.

Expected time: 4 to 6 hours of runs and about 2 hours of judging. The ceiling is 18 hours of runs, if every case
uses its whole 30 minutes.

## Rules

- **Change no file of the repository.** If the harness is wrong, write down what you saw and stop; do not patch it.
- Run the steps in order, one at a time. Do not start two runs at once: they would share the model.
- Do not stop, restart or update the `wiki` container, and do not replace the Wikipedia file.
- Do not delete anything. Step 2 moves old runs aside; it does not remove them.
- A key, if the model server needs one, is already in the shell as `OPENAI_API_KEY` or `JUDGE_API_KEY`. Never put a
  key on a command line or into a file.
- Do not push, and do not commit.

## 1. Get the code and check it

```bash
cd /home/paul/programming/skills
git status --short            # must print nothing; if it prints something, stop and report it
git checkout decompose-core && git pull --ff-only
git log --oneline -1          # write this line into the report
python3 dev/atomic-decompose/selftest.py
cd dev/atomic-decompose/research && python3 research.py check
docker ps --filter name=wiki --format '{{.Names}} {{.Status}}'      # must show `wiki` as Up
```

If `git pull --ff-only` refuses, stop and report it: do not merge, reset or stash.

## 2. Move the runs of 16 December aside

They were made without a working time limit and must not be mixed with the new ones.

```bash
mkdir -p ~/ad-bench/research-20261216
mv ~/ad-bench/research/bare-20261216-* ~/ad-bench/research/skill-20261216-* ~/ad-bench/research-20261216/
ls ~/ad-bench/research        # no folder that starts with bare-, skill- or skill-sub- may be left
```

## 3. The settings

Use exactly the settings of 16 December. They are in `~/ad-bench/research-chain-20261216.sh` (the flags of its
`research.py run` and `research.py judge` lines) and in `~/ad-bench/research-20261216/bare-20261216-190326/run.json`.
Put them into the shell once:

```bash
BASE=http://192.168.1.134:18080/v1     # the model's endpoint, as in the chain script
MODEL=<the --model of the chain script, letter for letter>
WIKI=<the --wiki-url of the chain script>
SAME="--base-url $BASE --model $MODEL --context 131072 --pi 1.10.0 --wiki-url $WIKI --minutes 30 --times 2"
```

If the chain script names other values than these, the chain script is right.

## 4. The runs

Each command makes two runs of six cases. Write each command's whole output to the log named here.

```bash
cd /home/paul/programming/skills/dev/atomic-decompose/research
python3 research.py run bare      $SAME 2>&1 | tee    ~/ad-bench/research-0.8.2.log
python3 research.py run skill     $SAME 2>&1 | tee -a ~/ad-bench/research-0.8.2.log
python3 research.py run skill-sub $SAME 2>&1 | tee -a ~/ad-bench/research-0.8.2.log
```

A run prints one line per case when the case ends. A case may take up to 30 minutes and prints nothing while it
runs; that is normal. Do not interrupt a run because it is quiet.

After each command, before the next one: `docker ps --format '{{.Names}}' | grep adr-` must print nothing (the
run removes its own containers).

## 5. Judge and sum up

```bash
python3 research.py judge --judge-url $BASE --judge-model $MODEL 2>&1 | tee -a ~/ad-bench/research-0.8.2.log
python3 research.py summary 2>&1 | tee ~/ad-bench/research-0.8.2-summary.txt
```

Use the judge flags of the chain script if they differ. `judge` can be run again after a failure: it goes on where
it stopped. Skip the judging of a run that did not finish (step "When something fails").

## 6. The report

Write `~/ad-bench/reports/2026-12-17-research-0.8.2.md` with, in this order and nothing left out:

1. The `git log --oneline -1` line of step 1, and the start and end time of every step.
2. The whole of `~/ad-bench/research-0.8.2-summary.txt`, unchanged, in a code block.
3. The output of this command, unchanged, in a code block:

   ```bash
   cd ~/ad-bench/research && for f in */d*/case.json; do python3 -c "
   import json, sys
   c = json.load(open(sys.argv[1]))
   print(sys.argv[1].split('/')[0], c['case'][4:30], c['ended'], c['minutes'], 'min', c['wiki'], 'report', c['report_chars'],
         'written', c.get('report_written'), 'sessions', c.get('sessions'), c['plans'])" $f; done
   ```

4. Everything that failed, was retried or looked wrong, with the exact message.

Do not interpret the results and do not compare them with other benchmarks: the figures are what is wanted.

## When something fails

- **`run` stops before the first case** ("not sealed", "does not answer", "refuses the request"): the model server
  or the `wiki` container is not reachable. Check that both answer (`curl -s $BASE/models`,
  `curl -s 'http://localhost:8090/search?pattern=alto&format=xml&pageLength=1'`), wait five minutes and run the same
  command once more. If it stops again, stop everything and write the report.
- **`run` stops with "no tool call in this case"**: the agent never acted. The run stays unfinished and is not
  judged. Run the same command once more. If it stops again, go on to the next arm and say so in the report.
- **A run is cut off** (the machine slept, the shell ended): its folder has no `finished_at` in `run.json` and
  `summary` marks it NOT FINISHED. Leave the folder where it is and run the same arm again with `--times 1` for
  each run that is missing.
- **`judge` fails**: run it again, twice at most. Then write the report with what was judged.
- **Anything else**: write down the command and its last 40 lines of output, and go on to the next step if that
  step does not need the one that failed. Never repair by editing the code.

## What the arms are

| Arm | What runs |
|---|---|
| `bare` | The agent alone. Run again because the bare runs of 16 December had no working time limit. |
| `skill` | The agent with `atomic-decompose` 0.8.2: follow-ups a node reports have to be taken up or parked before the plan can stand, and the plan names its deliverable. |
| `skill-sub` | The same, in a container that has a `subagent <file>` command; the skill hands nodes out to sub-agents with `next --many`. |

The predictions these runs are held against are in `../PARE-BACK.md`, sections 20 and 22. Do not read them into
the report.
