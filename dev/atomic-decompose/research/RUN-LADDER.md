# Run the ladder baselines (instructions for the agent on the benchmark machine)

You are asked to build one list, run two baseline arms up a ladder of three sizes, and write down what came out.
No skill runs here. Nobody is there to answer questions: follow this file, and where something fails do what
"When something fails" says. What the ladder is and what its results will decide: `../PARE-BACK.md` section 24.

Expected time: about 5 hours (two runs of `bare` at up to 10 + 30 + 90 minutes, two of `closed` at 3 × 5). The local
model only; nothing is paid for.

## Rules

- **Change no file of the repository.** If the harness is wrong, write down what you saw and stop; do not patch it.
- One step at a time. Do not start two runs at once: they would share the model.
- Do not stop, restart or update the `wiki` container, and do not replace the Wikipedia file.
- Do not delete anything, do not push and do not commit.
- A key, if the model server needs one, is already in the shell as `OPENAI_API_KEY`. Never put a key on a command
  line or into a file.

## 1. Get the code and check it

```bash
cd /home/paul/programming/skills
git status --short            # must print nothing; if it prints something, stop and report it
git checkout decompose-core && git pull --ff-only
git log --oneline -1          # write this line into the report
cd dev/atomic-decompose/research && python3 research.py check && python3 ladder.py check
docker ps --filter name=wiki --format '{{.Names}} {{.Status}}'      # must show `wiki` as Up
```

## 2. Build the list

```bash
python3 ladder.py gold --wiki-url http://localhost:8090 2>&1 | tee ~/ad-bench/ladder-gold.log
```

It reads the people linked from "List of astronomers" in the Wikipedia copy, keeps 200 born 1800 to 1899 whose
opening sentence gives both years, and prints 20 of them with that sentence. **Compare the two years of each of the
20 with its sentence.** If one is wrong, or the command stops ("only N of M ... can be used"), stop here and write
the report with the whole log: do not run the arms on a list that is in doubt. Run `gold` once only; every run must
use the same list.

## 3. The settings

The same model, context and Pi version as the research runs of 17 December (`~/ad-bench/research/*/run.json`):

```bash
BASE=http://192.168.1.134:18080/v1
MODEL=<the "model" of that run.json, letter for letter>
WIKI=<its "wiki_url">
SAME="--base-url $BASE --model $MODEL --context 131072 --pi 1.10.0 --times 2"
```

## 4. The runs

```bash
python3 ladder.py run closed $SAME                  2>&1 | tee    ~/ad-bench/ladder.log
python3 ladder.py run bare   $SAME --wiki-url $WIKI 2>&1 | tee -a ~/ad-bench/ladder.log
python3 ladder.py summary 2>&1 | tee ~/ad-bench/ladder-summary.txt
```

A run prints one line per rung when the rung ends, and nothing while it runs (up to 90 minutes): that is normal.
There is no judging step: the score is counted by the program.

## 5. The report

Write `~/ad-bench/reports/2026-12-17-ladder.md` with, in this order and nothing left out:

1. The `git log --oneline -1` line of step 1, and the start and end time of every step.
2. The whole of `~/ad-bench/ladder-gold.log`, and the result of your comparison of the 20.
3. The whole of `~/ad-bench/ladder-summary.txt`, unchanged, in a code block.
4. For each `bare` rung, how the agent went about it, in one or two lines, from
   `~/ad-bench/ladder/bare-*/rung-*/agent/sessions/*.jsonl`: one page at a time, or a shell loop over the titles?
   Did it stop before the list was finished, and what did it say?
5. Everything that failed, was retried or looked wrong, with the exact message.

Do not interpret the scores: the figures are what is wanted.

## When something fails

- **`run` stops before the first rung** ("not sealed", "does not answer"): check that the model and the `wiki`
  container answer, wait five minutes and run the same command once more. If it stops again, write the report.
- **`run` stops with "no tool call at this rung"**: run the same command once more; if it stops again, go on to the
  next arm and say so in the report.
- **A run is cut off**: `summary` marks it NOT FINISHED. Leave the folder and run the same arm with `--times 1`.
- **Anything else**: write down the command and its last 40 lines of output. Never repair by editing the code.
