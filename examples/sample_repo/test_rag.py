"""Tests for the bundled sample repo (also demo input data)."""

import rag
from fake_embed import embed


def test_answer_end_to_end():
    result = rag.answer("what is a graph?", ["a graph connects nodes"])
    assert "graph" in result


def test_answer_says_dont_know_when_no_evidence():
    assert rag.answer("anything?", []) == "I don't know."


def test_embed_returns_unit_vector():
    vector = embed("embed text into vector")
    assert abs(sum(v * v for v in vector) - 1.0) < 1e-6
