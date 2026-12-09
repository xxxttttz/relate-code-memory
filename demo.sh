#!/usr/bin/env bash
# Demo: code-graph memory in one loop — import, ask, remember, recall.
#
#   ./demo.sh
#
# Runs from the project root with the venv Python. Rebuilds ./graph from
# the example repo (examples/sample_repo), so recorded demo tasks are fresh
# on every run. No network, no API key.
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python

echo "== 1. import the example repo into the graph =="
$PY import_repo.py examples/sample_repo --show rag.answer

echo
echo "== 2. ask the graph: which functions answer a question? =="
$PY query_repo.py "answer a question" --k 3

echo
echo "== 3. recall past tasks for a similar job — nothing yet =="
$PY sessions.py similar "answer a question" --k 3

echo
echo "== 4. record the finished task: what it touched, how it ended =="
$PY sessions.py record "implement rag.answer" \
  --touched rag.answer,test_rag.test_answer_end_to_end \
  --outcome "6 tests pass"

echo
echo "== 5. same question again — the graph now remembers =="
$PY sessions.py similar "answer a question" --k 3

echo
echo "== 6. a second task, then recall groups by topic =="
$PY sessions.py record "embed text into vector" \
  --touched fake_embed.embed,fake_embed._seed \
  --outcome "6 tests pass"
$PY sessions.py similar "embed text into vector" --k 3
