#!/usr/bin/env python3
"""Record a finished task into the graph, or recall similar past tasks.

Usage:
    python sessions.py record "implement rag.answer" \\
        --touched rag.answer,test_rag.test_answer_end_to_end \\
        --outcome "6 tests pass"
    python sessions.py similar "answer a question" [--k 3]

Run `python import_repo.py <repo>` first; re-importing wipes recorded
tasks (see relate_code_memory/sessions.py).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from relate_code_memory.sessions import (
    record_task,
    render_similar,
    similar_tasks,
)


def main() -> None:
    ap = argparse.ArgumentParser(description="Session writeback for the code graph.")
    ap.add_argument("--db", default="graph", help="Relate store path (default: graph)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    rec = sub.add_parser("record", help="record a finished task")
    rec.add_argument("title", help="what the task was")
    rec.add_argument("--touched", required=True,
                     help="comma-separated qualified function names the task changed")
    rec.add_argument("--outcome", default="",
                     help="how it ended, e.g. '6 tests pass'")

    sim = sub.add_parser("similar", help="recall past tasks like a new query")
    sim.add_argument("query", help="what the new task is about")
    sim.add_argument("--k", type=int, default=3, help="top-k past tasks (default: 3)")

    args = ap.parse_args()
    if args.cmd == "record":
        touched = [t.strip() for t in args.touched.split(",") if t.strip()]
        result = record_task(args.db, args.title, touched, outcome=args.outcome)
        print(f"recorded task: {result['title']}")
        print(f"  outcome: {result['outcome'] or '-'}")
        print(f"  touched: {', '.join(result['touched_matched']) or '(none)'}")
        if result["touched_missing"]:
            print(f"  not in graph (skipped): {', '.join(result['touched_missing'])}")
    else:
        tasks = similar_tasks(args.db, args.query, k=args.k)
        print(render_similar(args.query, tasks))


if __name__ == "__main__":
    main()
