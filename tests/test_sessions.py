"""Tests for session writeback (stdlib unittest, no pytest).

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

from relate_code_memory.sessions import record_task, similar_tasks
from relate_code_memory.store import build_graph, stats

EXAMPLE_REPO = Path(__file__).resolve().parent.parent / "examples" / "sample_repo"


class SessionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / "graph")
        build_graph(self.db, str(EXAMPLE_REPO))

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_creates_task_and_touched_edges(self):
        result = record_task(
            self.db, "implement rag.answer",
            ["rag.answer", "test_rag.test_answer_end_to_end"],
            outcome="6 tests pass",
        )
        self.assertEqual(result["touched_matched"],
                         ["rag.answer", "test_rag.test_answer_end_to_end"])
        self.assertEqual(result["touched_missing"], [])
        self.assertEqual(
            stats(self.db)["functions"], 11,  # recording adds no functions
        )

    def test_record_reports_functions_not_in_graph(self):
        result = record_task(
            self.db, "fix something",
            ["rag.answer", "no_such_module.no_such_fn"],
            outcome="done",
        )
        self.assertEqual(result["touched_matched"], ["rag.answer"])
        self.assertEqual(result["touched_missing"],
                         ["no_such_module.no_such_fn"])

    def test_similar_task_recalls_touched_functions(self):
        record_task(
            self.db, "implement rag.answer",
            ["rag.answer", "test_rag.test_answer_end_to_end"],
            outcome="6 tests pass",
        )
        tasks = similar_tasks(self.db, "answer a question", k=3)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["title"], "implement rag.answer")
        self.assertEqual(tasks[0]["outcome"], "6 tests pass")
        self.assertEqual(tasks[0]["touched"],
                         ["rag.answer", "test_rag.test_answer_end_to_end"])

    def test_similar_task_empty_before_any_record(self):
        self.assertEqual(similar_tasks(self.db, "answer a question", k=3), [])

    def test_similar_task_ranks_closest_first(self):
        record_task(self.db, "implement rag.answer",
                    ["rag.answer"], outcome="done")
        record_task(self.db, "embed text into vector",
                    ["fake_embed.embed"], outcome="done")
        tasks = similar_tasks(self.db, "answer a question", k=3)
        self.assertEqual(tasks[0]["title"], "implement rag.answer")
        self.assertEqual(tasks[0]["touched"], ["rag.answer"])


if __name__ == "__main__":
    unittest.main()
