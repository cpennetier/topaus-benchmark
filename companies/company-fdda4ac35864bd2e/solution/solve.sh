#!/bin/sh
# The reference answer, given through the same four tools as any agent's.
set -eu
exec python3 -I "$(dirname "$0")/solve.py"
