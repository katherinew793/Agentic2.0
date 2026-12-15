#!/usr/bin/env bash
# Hackathon requirement #3: memory across a fresh start.
# Every command below is a separate process: nothing is kept in memory
# between them, so the only way step 3 can know the new fact is cognee's
# memory on disk.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"
Q="Who is in charge of food?"
quiet() { "$PY" -m teammemory "$@" 2>/dev/null; }

echo "== 0. Start clean: remove earlier demo notes"
quiet forget-note --all

echo; echo "== 1. Ask before teaching anything"
quiet ask "$Q"

echo; echo "== 2. Teach a new fact (saved into cognee's 'notes' dataset)"
quiet teach "Ben Lopez has taken over food and drinks from Chloe Park, who is out sick this week." --author "Emma Clark"

echo; echo "== 3. Fresh start: a new process asks the same question"
quiet ask "$Q"

echo; echo "== Notes on disk"
quiet notes
