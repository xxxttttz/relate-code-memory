#!/usr/bin/env python3
"""Import a Python repo into a Relate code graph.

Usage:
    python import_repo.py <repo_path> [--db graph] [--show FUNCTION]

Example:
    python import_repo.py examples/sample_repo --show rag.answer
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from relate_code_memory.store import build_graph, neighbourhood, stats


def main() -> None:
    ap = argparse.ArgumentParser(description="Import a Python repo into Relate.")
    ap.add_argument("repo", help="path to the repo to import")
    ap.add_argument("--db", default="graph", help="Relate store path (default: graph)")
    ap.add_argument("--show", default=None,
                    help="qualified function name to show the neighbourhood of")
    args = ap.parse_args()

    counts = build_graph(args.db, args.repo)
    print(f"imported {args.repo} -> {args.db}")
    print("counts:", counts)
    print("stats:", stats(args.db))

    if args.show:
        nb = neighbourhood(args.db, args.show)
        print(f"\nneighbourhood of {args.show}:")
        print("  self:", nb["function"])
        print("  calls:", [r["qualified"] for r in nb["calls"]])
        print("  called_by:", [r["qualified"] for r in nb["called_by"]])


if __name__ == "__main__":
    main()
