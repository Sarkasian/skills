# Long-task benchmark

One graded job that is too large for a small context window, run with and without the skill, on your own model. It answers one question: does the skill let a model with a 64k context finish more of a long job than the same model alone?

## The job

`commit0-multilib-tdd` from [LHTB](https://github.com/zli12321/LHTB) (Apache 2.0), fetched at a pinned commit. Three Python libraries (TinyDB, sortedcontainers, cachetools) have every function body removed. The agent writes them again from the docstrings and documentation. The score is how many of 784 hidden tests pass.

[Harbor](https://github.com/laude-institute/harbor), also pinned, runs the Pi agent on the job in a Docker container. The container reaches your model's endpoint and nothing else on the internet, so the agent cannot download the libraries.

Reference scores from a hosted model with a context of about one million tokens (Gemini 3.8 Flash, one run each, in the Cursor CLI): 667 of 784 without the skill, 662 with it. That job fitted in one context, so the skill had nothing to add.

## The three arms

| Arm | What runs |
|---|---|
| `bare` | The agent alone. |
| `skill` | The agent is told to use the skill and does every item itself, in one session. The plan and its state are on disk, so they survive a compaction. |
| `fresh` | The agent is told to use the skill and to give each item to a fresh agent with an empty context (`bench-exec.sh`, a second Pi process). Experimental: the plumbing is tested, but no model has run it. |

Run `bare` and `skill` first. `fresh` is the arm closest to how the skill is meant to work at a small context.

## What you need

- WSL (or Linux) with `git`, Docker and [`uv`](https://docs.astral.sh/uv/). With Docker Desktop, turn on its WSL integration for your distribution.
- About 3 GB of disk, and internet for the first run (Harbor, the benchmark, the task image and Pi are downloaded once).

`python3 bench.py check` says what is missing.

## The model endpoint

The agent runs in a container, so `localhost` will not reach your model. Give the address of the machine as the container sees it:

- Make the model server listen on all interfaces (`0.0.0.0`), not only on `127.0.0.1`.
- Use the machine's own network address in `--base-url`, for example `http://192.168.1.50:8000/v1`. In WSL, `hostname -I` prints the address of the WSL side; for a server on the Windows side use the Windows address (`ipconfig`), and let it through the Windows firewall.
- The endpoint must speak the OpenAI chat-completions protocol, with tool calls.
- If it needs a key, set `OPENAI_API_KEY` in the shell before `run`. Otherwise leave it unset.

## Run it

```bash
cd dev/atomic-decompose/bench
python3 bench.py check

python3 bench.py run bare  --base-url http://<address>:<port>/v1 --model <name> --context 64000
python3 bench.py run skill --base-url http://<address>:<port>/v1 --model <name> --context 64000
python3 bench.py run fresh --base-url http://<address>:<port>/v1 --model <name> --context 64000

python3 bench.py summary
```

- `--context` is the context window the model is loaded with. Pi compacts the conversation when it comes within 16,384 tokens of it and keeps the last 20,000. Those defaults do not fit a window much below 48,000, and this script does not change them: run at 64,000.
- `--hours` is the agent's time limit (default 5, the benchmark's own). Use the same value for every arm.
- `--max-output` is the largest reply, if your server sets one. `--pi <version>` runs your Pi version in place of the latest.
- Every `pytest` run in the container has a limit of 120 seconds per test, and the instruction tells the agent to give every wait a deadline. Without that, one deadlock in the agent's own tests used 4 h 18 min of a 5 h run.
- A run stays in the foreground. Start it in `tmux`, or with `nohup ... &`, so that closing the terminal does not end it.
- Everything goes under `~/ad-bench` (`--home` changes that): `runs/<arm>-<time>/` holds each run.

To run several arms in order as one **fail-fast chain**, use `launch` instead of separate `run` calls:

```bash
python3 bench.py launch --base-url http://<address>:<port>/v1 --model <name> --context 64000 \
  --arms bare skill --hours 5
```

It runs each arm in turn under `bench-watchdog.py` (the same inactivity watchdog the `run-bare-skill.sh` chain uses) and **stops at the first crashed trial or nonzero arm exit**, so a frozen tool call or a dead model server does not burn hours on the remaining arms. Every line is appended to `runs/launch-<time>/watchdog.status` as it happens. `run` still works and keeps a single arm in the foreground.

To **block on one run folder until it settles** — and be told whether it finished or failed — use `watch`:

```bash
python3 bench.py watch ~/ad-bench/runs/skill-<time> --poll-sec 60
```

It re-reads the trial's `result.json` on an interval and exits 0 when the trial is done, 1 when it crashed (a non-null `exception_info`) or the folder is removed, and prints a one-line `WATCH ...` summary. A `reward` of `None` is not a failure signal — the score comes from the hidden verifier, not `result.json` — so `watch` judges only the crash signal.

To try the harness without your model: `python3 bench.py mock` in one terminal, then a run with `--base-url http://<address>:8765/v1 --model mock --hours 0.2`. It ends in about a minute with a score of 0.

## What to send back

The output of `python3 bench.py summary`. For each run it gives:

- the score, in total and per library;
- the agent's minutes and tokens;
- how many model turns and tool calls there were, and **how often the context was compacted**;
- for the skill arms, what the engine recorded: items planned and finished, how often the plan was changed, and each discovery an executor reported with `done --found`.

Then the output of `python3 bench.py analyze`. It reads the logs the runs already hold and starts no model. For each run it adds:

- when each compaction happened, how often a file was read again, how many tool calls passed from a compaction to the next edit, and whether the agent asked the engine where it was (`status` or `next`) after a compaction;
- how often the tests ran, and the longest stretch without a test run;
- when each library was first and last edited;
- the kinds of failure per library, and the private names the hidden tests looked for and did not find;
- for a skill run, one line per plan item: how it ended, its tries and its minutes.

- from the session log: how full the context was (the peak in each ten minutes, in thousands of tokens), minutes in the model and in tools, output tokens per second, why each model turn stopped, tool errors, the five slowest commands, the longest silence, the minutes spent on each library, the agent's own test results over time (`minute:passed/failed`), and for a skill run every engine command with its minute, every engine error code and every file of the skill that was read;
- from the sensors (below): the container's peak memory and process count, the process that lived longest, and the score over time;
- the passes per test file, and the last line the grader printed for each library.

It ends with three comparisons, test by test: the last `bare` run against the last `skill` run, against the last `fresh` run, and the last two `bare` runs against each other. The last one shows how much one arm differs from itself, which is the size a difference between arms has to beat.

If a skill run looks wrong, also keep its folder `runs/<arm>-<time>/`: the trial's `artifacts/` holds the saved task, and `agent/pi/` the session logs.

## Sensors

`run` records more than the score, because a run takes hours and cannot be repeated to look at one thing.

- `bench.json` holds the settings, the commit, a hash of `bench.py` and of the skill's files, the image, the Docker version, the host, and the endpoint's answer to `/models`. The key is never stored.
- `sensors/samples.jsonl` gets one line every 30 seconds: the container's CPU, memory and process count, and every process older than two minutes. A hung test run shows here.
- `sensors/snap-NNN/` gets a copy of the libraries, the agent's tests and the skill's saved task every 10 minutes (`--snap-minutes`). Each copy is about 11 MB, so a five-hour run takes about 350 MB.
- `sensors/errors.log` holds anything a sensor could not do. A sensor that fails never stops the run.

After the runs, `python3 bench.py curve` grades every copy with the hidden tests, in a container with no network. No model runs; allow a few minutes per run. It prints the score over time per library, the stubs left, and the tests gained and lost between copies, which shows when the agent broke something that worked. It also runs the agent's own tests against the reference libraries: a test that fails there is a wrong test. Run `curve` before `analyze`, which prints the same lines.

## Reading the result

- `bare` scores well below 667 and a skill arm recovers much of the gap: the skill helps at this context size.
- `bare` scores about 667 with few compactions: the job is too small for this model to lose its place, and a longer job is needed.
- Both score low, with many compactions in both: the skill does not help as it is run, and the engine's record shows where it went wrong (a plan of one item, no items finished, no executor started).

One run per arm shows only a large difference. Repeat an arm before trusting a gap of less than about 50 tests.
