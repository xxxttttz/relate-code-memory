#!/usr/bin/env python3
"""Ask the code graph a question: hybrid search + neighbourhood context.

Usage:
    python query_repo.py "how do I answer a question" [--db graph] [--k 5]

Prints the fused hits and, for each one, the functions it calls and
the functions that call it — the connected context an agent needs
before editing code. Run `python import_repo.py <repo>` first.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from relate_code_memory.retrieval import agent_context, render_context


def main() -> None:
    ap = argparse.ArgumentParser(description="Query the code graph.")
    ap.add_argument("query", help="natural-language / keyword query")
    ap.add_argument("--db", default="graph", help="Relate store path (default: graph)")
    ap.add_argument("--k", type=int, default=5, help="top-k hits (default: 5)")
    ap.add_argument("--depth", type=int, default=1,
                    help="neighbourhood depth, 1 or 2 (default: 1)")
    args = ap.parse_args()

    ctx = agent_context(args.db, args.query, k=args.k, depth=args.depth)
    print(render_context(ctx))
    if not ctx["hits"]:
        print("(no hits — try a function name or a word from a docstring)")


if __name__ == "__main__":
    main()
