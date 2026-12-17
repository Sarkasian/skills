# Research benchmark

Does an agent with `atomic-decompose` research a question more widely and more deeply than the same agent
without it? The questions and the grading are [DRBench Pro](https://github.com/ZJU-REAL/DRBenchPro)'s; the
harness around them is `research.py` and `wiki.py`.

## What is tested

- The agent gets one paragraph: a question about a topic. Nothing else.
- Each question has about 300 facts the agent never sees. About 10 are one link from the topic's Wikipedia page,
  about 50 two links and about 250 three links. A report holds them only if the agent searched, opened pages and
  followed what it found there.
- A judge model marks which facts the report states. DRBench Pro's program turns the marks into **Breadth** (how
  many directions from the topic are covered), **Depth** (how far each chain was followed) and **Overall**
  (the square root of Breadth times Depth). `summary` prints them as points out of 100.
- Six cases are fixed in `research.py` (`CASES`): the first case of every fourth subject area. About 1,800 facts.

It does not test asking the user, checks on code, or resuming. It rewards stated facts, not good writing.

## Set up, once

1. **The Wikipedia copy** (52.7 GB, text only, used as it is). Do not replace it with a newer file: every run
   that is compared must have read the same copy.

   ```bash
   mkdir -p ~/wiki && cd ~/wiki
   wget -c https://download.kiwix.org/zim/wikipedia/wikipedia_en_all_nopic_2026-06.zim
   echo "441a56d9e05b2d98f8ae9acb7986a513ed47904d73852c92dc6b7d50baa122e5  wikipedia_en_all_nopic_2026-06.zim" | sha256sum -c
   docker run -d --name wiki --restart unless-stopped -v ~/wiki:/data:ro -p 8090:8080 \
     ghcr.io/kiwix/kiwix-serve:3.8.2 wikipedia_en_all_nopic_2026-06.zim
   curl -s 'http://localhost:8090/search?pattern=xerox+alto&format=xml&pageLength=2' | grep '<title>'
   ```

   The last line prints page titles when the copy is served.

2. `python3 research.py check` tests the parts without a model or Docker.

DRBench Pro itself (the questions, the hidden facts and the scoring; about 20 MB) needs no step: `run` and
`judge` fetch it from GitHub at a pinned commit into `~/ad-bench/DRBenchPro`, once. `judge` runs it with `uv`.
To use a clone of your own, give `--drbp <folder>` before the command name.

## Run

To run the comparison of 0.8.2 unattended, follow [`RUN-0.8.2.md`](RUN-0.8.2.md).

```bash
python3 research.py run bare  --base-url http://<address>:<port>/v1 --model <name> --context <tokens> \
    --pi <version> --wiki-url http://<address>:8090 --times 2
python3 research.py run skill ...the same... --times 2
python3 research.py run skill-sub ...the same... --times 2   # the skill in a harness that has sub-agents
python3 research.py judge --judge-url http://<address>:<port>/v1 --judge-model <name>
python3 research.py summary
```

- `--base-url` and `--wiki-url` are addresses **as a container reaches them**: not `localhost`. On Linux the
  machine itself is usually `172.17.0.1` from a container (`docker network inspect bridge` shows it).
- `--times 2` is two runs, each one pass over the cases. `--minutes` is the time limit of one case (default 30);
  `--cases <id> ...` runs other cases, for a first timing of one.
- `judge` marks every finished run that is not judged yet and can be run again after a failure. The judge is
  asked at temperature 0, 40 facts a request (`--chunk`). A key goes in `JUDGE_API_KEY` or `OPENAI_API_KEY` in
  the shell, never on the command line.
- `mock` is a stand-in model and judge on port 8765: it proves the harness and costs nothing.
- Runs go to `~/ad-bench/research/<arm>-<time>/` (`--home` moves it): `run.json`, and per case `case.json`
  (how it ended, minutes, searches, pages opened, the skill's plans), `work/report.md`, the skill's saved task
  and Pi's session log. `judge/` holds the marks and `metrics.json`.

## The container is sealed

The hidden facts are public, so the agent must not reach the internet. Each run makes a Docker network without
a way out and one helper container that passes on two ports only: the model and the Wikipedia copy. `run` tests
this before the first case and stops when the container can reach outside.

The helper sends the model's requests on with the model's own address as their `Host`. Some model servers
refuse a request that names another host with 403 (a guard against DNS rebinding). `run` also asks the model
for its list of models through the helper before the first case, and stops a run at the first case in which
the agent made no tool call: such a run stays unfinished and is not judged.

## Reading a result

- Bare is run twice first. How far those two runs are apart is the noise; `summary` prints it. A difference
  between the skill and bare counts only when it is larger.
- The bare runs stay the baseline while the model and its settings, the context, the Pi version, the Wikipedia
  file, the judge, the cases and the time limit are the same. Change one and bare is run again.
- Write the prediction down before a skill run, as for the coding benchmark (`../PARE-BACK.md`, section 13).
- A case without a report is judged as an empty report: it scores 0 and counts.
- The scores are not comparable with the paper's: another Wikipedia copy, another judge, six cases.

## Limits

- ponytail: there is no stall guard here as in `bench.py`; a case ends at its time limit, and a shell call at the
  image's 900 s. Add the guard if a case is seen hanging.
- The runs of 16 December had no working time limit (the stop used a program the image lacks): one bare case
  ran 42.5 minutes. Since then a case is stopped at its limit, with everything it left running.
- The Wikipedia file is from June 2026 and the facts from a July 2026 copy: a few facts may not be in the file.
  It is the same for both arms.

## The `skill-sub` arm

The skill with sub-agents. Pi 1.10.0 has none of its own, so the container gets a command, `subagent <file>`, that
starts a second Pi session with its own context and tells it to read the file; the prompt says the harness has it.
The skill then hands nodes out with `next --many` and each sub-agent does one node and runs `done` for it. A
sub-agent's sessions and `wiki` calls are recorded with the main agent's; `case.json` counts the sessions. The time
limit covers everything: when it is reached, every process in the container is stopped.

## The ladder

`ladder.py` is a second benchmark on the same parts: a table of years to fill for 10, 50 and 200 people, graded by a
program, for a `closed` arm (memory only) and a `bare` arm (with `wiki`). It shows where a bare agent breaks as the
task grows. `python3 ladder.py --help` describes it, [`RUN-LADDER.md`](RUN-LADDER.md) runs it, and `../PARE-BACK.md`
section 24 says what each outcome would mean.
