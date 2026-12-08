"""Hybrid retrieval + the agent query interface.

Two Relate indexes over ``Function`` nodes (created by ``store.build_graph``):

- ``function_embedding`` — vector index on ``f.embedding`` (cosine),
- ``function_text`` — full-text (BM25) index on ``f.text``.

``hybrid_search`` runs both and fuses the ranked lists with reciprocal
rank fusion (RRF, k=60), following Relate's own hybrid-search guide:
each list contributes ``1 / (60 + rank)`` per hit and the shares add up,
so the two incomparable scores never have to be compared directly.

``agent_context`` is the interface a coding agent calls: one query in,
the top-k relevant functions out, each expanded to its call
neighbourhood (callers + callees) — the connected context BM25 alone
cannot see. ``render_context`` turns that into plain text to paste
into an agent prompt.

The embedding is pluggable: pass ``embed=`` any callable
``text -> list[float]`` (a real embedding model) to replace the
deterministic hashed-token default from ``embeddings.py``.
"""

from __future__ import annotations

from typing import Callable

from .embeddings import embed_text
from .store import _db, neighbourhood

_RRF_K = 60

_HYBRID_CYPHER = """
CALL () {
  MATCH (f:Function)
  SEARCH f IN (VECTOR INDEX function_embedding FOR $v LIMIT $k) SCORE AS score
  WITH f ORDER BY score DESC, f.qualified
  WITH collect(f) AS fs
  UNWIND range(0, size(fs) - 1) AS i
  RETURN fs[i] AS f, 'vector' AS list, i + 1 AS rank
  UNION ALL
  MATCH (f:Function)
  SEARCH f IN (FULLTEXT INDEX function_text FOR $q LIMIT $k) SCORE AS score
  WITH f ORDER BY score DESC, f.qualified
  WITH collect(f) AS fs
  UNWIND range(0, size(fs) - 1) AS i
  RETURN fs[i] AS f, 'fulltext' AS list, i + 1 AS rank
}
WITH f, sum(1.0 / ($rrf_k + rank)) AS rrf,
     min(CASE list WHEN 'vector' THEN rank END) AS vector_rank,
     min(CASE list WHEN 'fulltext' THEN rank END) AS fulltext_rank
ORDER BY rrf DESC, f.qualified LIMIT $k
RETURN f.qualified AS qualified, f.file AS file, f.line AS line,
       f.text AS text, vector_rank, fulltext_rank, rrf
"""


def _connect(db_path: str):
    return _db(db_path)


def search_vector(db_path: str, query: str, k: int = 5,
                  embed: Callable[[str], list[float]] = embed_text) -> list[dict]:
    """Top-k functions by vector similarity to the query."""
    with _connect(db_path) as db:
        cur = db.cursor()
        cur.execute(
            "MATCH (f:Function) "
            "SEARCH f IN (VECTOR INDEX function_embedding FOR $v LIMIT $k) SCORE AS score "
            "RETURN f.qualified AS qualified, f.file AS file, f.line AS line, score "
            "ORDER BY score DESC, f.qualified",
            {"v": embed(query), "k": k},
        )
        return cur.fetchall()


def search_text(db_path: str, query: str, k: int = 5) -> list[dict]:
    """Top-k functions by full-text (BM25) match on name/file/docstring."""
    with _connect(db_path) as db:
        cur = db.cursor()
        cur.execute(
            "MATCH (f:Function) "
            "SEARCH f IN (FULLTEXT INDEX function_text FOR $q LIMIT $k) SCORE AS score "
            "RETURN f.qualified AS qualified, f.file AS file, f.line AS line, score "
            "ORDER BY score DESC, f.qualified",
            {"q": query, "k": k},
        )
        return cur.fetchall()


def hybrid_search(db_path: str, query: str, k: int = 5,
                  embed: Callable[[str], list[float]] = embed_text) -> list[dict]:
    """RRF-fused vector + full-text search. Returns hits ranked by ``rrf``.

    Each hit carries ``qualified``, ``file``, ``line``, ``text``,
    ``vector_rank`` (or None), ``fulltext_rank`` (or None) and ``rrf``.
    """
    with _connect(db_path) as db:
        cur = db.cursor()
        cur.execute(_HYBRID_CYPHER,
                    {"v": embed(query), "q": query, "k": k, "rrf_k": _RRF_K})
        return cur.fetchall()


def agent_context(db_path: str, query: str, k: int = 5, depth: int = 1,
                  embed: Callable[[str], list[float]] = embed_text) -> dict:
    """One call for an agent: hybrid hits, each with its call neighbourhood.

    Returns ``{"query": ..., "hits": [...]}`` where each hit is a hybrid
    search row plus ``calls`` and ``called_by`` (lists of
    ``{"qualified": ..., "file": ...}``).
    """
    hits = hybrid_search(db_path, query, k=k, embed=embed)
    for hit in hits:
        nb = neighbourhood(db_path, hit["qualified"], depth=depth)
        hit["calls"] = [r["qualified"] for r in nb["calls"]]
        hit["called_by"] = [r["qualified"] for r in nb["called_by"]]
    return {"query": query, "hits": hits}


def render_context(context: dict) -> str:
    """Plain-text rendering of ``agent_context`` output, for an agent prompt."""
    lines = [f"Relevant functions for: {context['query']}"]
    for hit in context["hits"]:
        lines.append(
            f"- {hit['qualified']} ({hit['file']}:{hit['line']}) "
            f"[vector_rank={hit['vector_rank']}, "
            f"fulltext_rank={hit['fulltext_rank']}, rrf={hit['rrf']:.4f}]"
        )
        if hit["calls"]:
            lines.append(f"  calls: {', '.join(hit['calls'])}")
        if hit["called_by"]:
            lines.append(f"  called_by: {', '.join(hit['called_by'])}")
    return "\n".join(lines)
