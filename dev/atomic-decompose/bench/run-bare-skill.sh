#!/bin/bash
# Serial bench: bare then skill arm, detached. Logs to /tmp/ad-bench-<arm>.log
set -x
cd /home/paul/programming/skills/dev/atomic-decompose/bench
BASE=http://192.168.1.134:18080/v1
MODEL=Qwen3.8-Flash-Next
CTX=131072
HOURS=5

# Inactivity watchdog: harbor has no staleness detection, so a blocked tool
# call can burn the rest of a trial silently (see bench-watchdog.py header).
# Runs beside bench.py; the EXIT trap kills it when the chain ends.
python3 bench-watchdog.py --stale-min "${WATCHDOG_STALE_MIN:-20}" \
  > /tmp/ad-bench-watchdog.log 2>&1 &
WD=$!
cleanup() { kill $WD 2>/dev/null; }
trap cleanup EXIT

python3 bench.py run bare  --base-url $BASE --model $MODEL --context $CTX --hours $HOURS
python3 bench.py run skill --base-url $BASE --model $MODEL --context $CTX --hours $HOURS
python3 bench.py summary
# Post-run analysis (no model runs; curve before analyze, per bench/README.md):
python3 bench.py curve || true
python3 bench.py analyze || true
