#!/bin/sh
# Without a readable log there is no reward: a failure of the machinery is run again, not scored.
set -eu
mkdir -p /logs/verifier
exec python -I /tests/task_verify.py --log /var/log/company/events.jsonl --out /logs/verifier
