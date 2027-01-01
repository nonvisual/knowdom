#!/bin/sh
# Require the stale ranger order, not a parser error or another failed invariant.
set -eu
log=$(mktemp)
trap 'rm -f "$log"' EXIT
status=0
uv run --locked knowdom tlc --negative kingdom >"$log" 2>&1 || status=$?
cat "$log"
test "$status" -eq 12
grep -Fq 'Invariant FreshOrders is violated' "$log"
grep -Fq 'expected |-> 0, actual |-> 1' "$log"
echo "FreshOrders rejected a stale ranger order (exit $status)"
