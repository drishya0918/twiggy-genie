#!/usr/bin/env sh
# Run every gate CI runs, in parallel. Usage: sh scripts/check.sh [--fix]
BIN=.venv/Scripts; [ -d "$BIN" ] || BIN=.venv/bin
if [ "$1" = "--fix" ]; then "$BIN/ruff" check --fix -q . ; "$BIN/ruff" format -q . ; fi
OUT=$(mktemp -d)
{ "$BIN/ruff" check . && "$BIN/ruff" format --check -q . ; } > "$OUT/ruff" 2>&1 & R=$!
"$BIN/mypy" > "$OUT/mypy" 2>&1 & M=$!
"$BIN/pytest" -q > "$OUT/pytest" 2>&1 & T=$!
rc=0
wait $R || rc=1
wait $M || rc=1
wait $T || rc=1
cat "$OUT/ruff" "$OUT/mypy" "$OUT/pytest"
rm -r "$OUT"
exit $rc
