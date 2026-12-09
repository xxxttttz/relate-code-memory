"""Tests for hybrid retrieval + agent context (stdlib unittest, no pytest).

Run from the project root with the venv Python:
    .venv/bin/python -m unittest discover -s tests -v

Each test rebuilds the graph from the example repo (examples/sample_repo)
into a fresh temp directory store, so tests never touch ./graph.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from relate_code_memory.retrieval import (
    agent_context,
    hybrid_search,
    search_text,
    search_vector,
)
from relate_code_memory.store import build_graph, stats

EXAMPLE_REPO = Path(__file__).resolve().parent.parent / "examples" / "sample_repo"


class RetrievalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "graph")
        build_graph(self.db, str(EXAMPLE_REPO))

    def tearDown(self):
        self.tmp.cleanup()

    def test_graph_counts_unchanged(self):
        self.assertEqual(
            stats(self.db),
            {"files": 3, "functions": 11, "modules": 4,
             "defines": 11, "calls": 8, "imports": 5},
        )

    def test_hybrid_finds_answer(self):
        hits = hybrid_search(self.db, "answer", k=5)
        qualified = [h["qualified"] for h in hits]
        self.assertIn("rag.answer", qualified)
        # fused by both lists: rag.answer is rank 1 in full-text
        top = hits[0]
        self.assertEqual(top["qualified"], "rag.answer")
        self.assertEqual(top["fulltext_rank"], 1)

    def test_hybrid_finds_embed(self):
        hits = hybrid_search(self.db, "embed", k=5)
        qualified = [h["qualified"] for h in hits]
        self.assertIn("fake_embed.embed", qualified)

    def test_vector_and_text_agree_on_answer(self):
        self.assertEqual(search_vector(self.db, "answer", k=3)[0]["qualified"],
                         "rag.answer")
        self.assertEqual(search_text(self.db, "answer", k=3)[0]["qualified"],
                         "rag.answer")

    def test_agent_context_expands_neighbourhood(self):
        ctx = agent_context(self.db, "answer", k=3)
        hit = next(h for h in ctx["hits"] if h["qualified"] == "rag.answer")
        # rag.answer calls retrieve/format; two tests call it
        self.assertEqual(sorted(hit["calls"]),
                         ["rag.format_answer", "rag.retrieve_chunks"])
        self.assertIn("test_rag.test_answer_end_to_end", hit["called_by"])
        self.assertIn("test_rag.test_answer_says_dont_know_when_no_evidence",
                      hit["called_by"])

    def test_agent_context_embed_has_callees(self):
        ctx = agent_context(self.db, "embed", k=5)
        hit = next(h for h in ctx["hits"] if h["qualified"] == "fake_embed.embed")
        self.assertIn("fake_embed._seed", hit["calls"])
        self.assertIn("fake_embed._center", hit["calls"])


if __name__ == "__main__":
    unittest.main()
