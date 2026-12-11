#!/usr/bin/env python3
"""Render the code and task-memory graph as interactive HTML.

This is an optional view over the same Relate store used by the CLI. It
shows function CALLS edges and Task TOUCHED edges, keeping the picture
focused on the relationships an agent uses for context and recall.

Usage:
    pip install neo4j-viz
    python visualize_graph.py [--db graph] [--output graph.html]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import relate
from relate.viz import render_html, to_visualization_graph


QUERY = "MATCH p = ()-[:CALLS|TOUCHED]->() RETURN p"
CAPTIONS = {
    "Function": "qualified",
    "Task": "title",
    "File": "name",
    "Module": "name",
}


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render CALLS and TOUCHED relationships as interactive HTML."
    )
    parser.add_argument("--db", default="graph", help="Relate store path")
    parser.add_argument(
        "--output", default="graph.html", help="HTML file to write"
    )
    args = parser.parse_args()

    db = relate.connect(args.db)
    try:
        graph = to_visualization_graph(
            db.execute(QUERY), node_caption=CAPTIONS
        )
    finally:
        db.close()

    html = render_html(graph, width="100%", height="800px")
    output = Path(args.output)
    output.write_text(html.data, encoding="utf-8")
    print(
        f"wrote {output} "
        f"({len(graph.nodes)} nodes, {len(graph.relationships)} relationships)"
    )


if __name__ == "__main__":
    main()
