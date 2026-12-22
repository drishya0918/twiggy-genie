#!/usr/bin/env sh
# Run every gate CI runs. Usage: sh scripts/check.sh [--fix]
set -e
BIN=.venv/Scripts; [ -d "$BIN" ] || BIN=.venv/bin
if [ "$1" = "--fix" ]; then "$BIN/ruff" check --fix -q . ; "$BIN/ruff" format -q . ; fi
"$BIN/ruff" check .
"$BIN/ruff" format --check -q .
"$BIN/mypy"
"$BIN/pytest" -q
