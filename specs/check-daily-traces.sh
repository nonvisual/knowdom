#!/bin/sh
# A tool error or an unrelated invariant violation is not a successful mutation test.
set -eu
log=$(mktemp)
trap 'rm -f "$log"' EXIT
for fault in exercise assessment reward; do
    status=0
    uv run --locked --no-dev knowdom tlc --negative "$fault" >"$log" 2>&1 || status=$?
    cat "$log"
    field=$fault
    if [ "$fault" = exercise ]; then field=source; fi
    if [ "$status" -ne 12 ] ||
        ! grep -Fq 'Invariant TrustedSources is violated' "$log" ||
        ! grep -Fq 'school = "Pending"' "$log" ||
        ! grep -Fq "$field |-> \"Draft\"" "$log"; then
        exit 1
    fi
    echo "$fault: TrustedSources rejected pending schoolwork (exit $status)"
done
