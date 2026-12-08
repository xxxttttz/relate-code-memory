"""Session writeback: remember what a task touched, recall it next time.

A coding agent that only reads the code graph forgets what it did last
time. ``record_task`` writes a ``Task`` node after a task finishes:

    (Task {title, outcome})-[:TOUCHED]->(Function)

and ``similar_tasks`` finds past tasks like a new query (same RRF hybrid
search as ``retrieval.hybrid_search``, over Task nodes instead of
Function nodes) and returns each past task with the functions it
touched — so the next similar task starts from "last time this meant
changing X and Y", not from scratch.

The embedding is the same pluggable hashed-token placeholder as
``retrieval.py``: pass ``embed=`` any ``text -> list[float]`` callable
to swap in a real model.

v1 limits: re-running ``import_repo.py`` rebuilds the graph from
scratch (``DETACH DELETE``), which also wipes recorded tasks — import
first, record after. Task titles are not unique; each ``record_task``
call creates one Task node.
"""

from __future__ import annotations

from typing import Callable

from .embeddings import DIM, embed_text
from .store import _db, _lit

_RRF_K = 60

_TASK_HYBRID_CYPHER = """
CALL () {
  MATCH (t:Task)
  SEARCH t IN (VECTOR INDEX task_embedding FOR $v LIMIT $k) SCORE AS score
  WITH t ORDER BY score DESC, t.title
  WITH collect(t) AS ts
  UNWIND range(0, size(ts) - 1) AS i
  RETURN ts[i] AS t, 'vector' AS list, i + 1 AS rank
  UNION ALL
  MATCH (t:Task)
  SEARCH t IN (FULLTEXT INDEX task_text FOR $q LIMIT $k) SCORE AS score
  WITH t ORDER BY score DESC, t.title
  WITH collect(t) AS ts
  UNWIND range(0, size(ts) - 1) AS i
  RETURN ts[i] AS t, 'fulltext' AS list, i + 1 AS rank
}
WITH t, sum(1.0 / ($rrf_k + rank)) AS rrf,
     min(CASE list WHEN 'vector' THEN rank END) AS vector_rank,
     min(CASE list WHEN 'fulltext' THEN rank END) AS fulltext_rank
ORDER BY rrf DESC, t.title LIMIT $k
RETURN t.title AS title, t.outcome AS outcome,
       vector_rank, fulltext_rank, rrf
"""


def ensure_task_indexes(db_path: str) -> None:
    """Create the vector + full-text indexes over Task nodes (idempotent)."""
    with _db(db_path) as db:
        cur = db.cursor()
        cur.execute(
            "CREATE VECTOR INDEX task_embedding IF NOT EXISTS "
            "FOR (t:Task) ON (t.embedding) "
            "OPTIONS {indexConfig: {`vector.dimensions`: %d, "
            "`vector.similarity_function`: 'cosine'}}" % DIM
        )
        cur.execute(
            "CREATE FULLTEXT INDEX task_text IF NOT EXISTS "
            "FOR (t:Task) ON EACH [t.text]"
        )
        db.commit() if hasattr(db, "commit") else None


def record_task(db_path: str, title: str, touched: list[str],
                outcome: str = "",
                embed: Callable[[str], list[float]] = embed_text) -> dict:
    """Write one finished task into the graph.

    Creates ``(:Task {title, outcome})`` and a ``:TOUCHED`` edge to each
    named function that exists in the graph. Names that match no
    Function node are reported in ``touched_missing`` instead of
    failing the whole write.

    Returns ``{"title", "outcome", "touched_matched", "touched_missing"}``.
    """
    ensure_task_indexes(db_path)
    matched: list[str] = []
    missing: list[str] = []
    with _db(db_path) as db:
        cur = db.cursor()
        cur.execute(
            "CREATE (:Task {title: %s, outcome: %s, text: %s})"
            % (_lit(title), _lit(outcome), _lit(title))
        )
        cur.execute(
            "MATCH (t:Task {title: $title}) "
            "SET t.embedding = vector($v, %d, FLOAT32)" % DIM,
            {"title": title, "v": embed(title)},
        )
        for qualified in touched:
            cur.execute(
                "MATCH (f:Function {qualified: %s}) RETURN f.qualified AS q"
                % _lit(qualified)
            )
            if cur.fetchall():
                matched.append(qualified)
                cur.execute(
                    "MATCH (t:Task {title: %s}), (f:Function {qualified: %s}) "
                    "CREATE (t)-[:TOUCHED]->(f)"
                    % (_lit(title), _lit(qualified))
                )
            else:
                missing.append(qualified)
        db.commit() if hasattr(db, "commit") else None
    return {"title": title, "outcome": outcome,
            "touched_matched": matched, "touched_missing": missing}


def similar_tasks(db_path: str, query: str, k: int = 3,
                  embed: Callable[[str], list[float]] = embed_text) -> list[dict]:
    """Past tasks most similar to ``query``, each with the functions it touched.

    Each row carries ``title``, ``outcome``, ``vector_rank``,
    ``fulltext_rank``, ``rrf`` and ``touched`` (list of qualified names).
    """
    ensure_task_indexes(db_path)
    with _db(db_path) as db:
        cur = db.cursor()
        cur.execute(_TASK_HYBRID_CYPHER,
                    {"v": embed(query), "q": query, "k": k, "rrf_k": _RRF_K})
        rows = cur.fetchall()
        for row in rows:
            cur.execute(
                "MATCH (t:Task {title: %s})-[:TOUCHED]->(f:Function) "
                "RETURN f.qualified AS qualified ORDER BY f.qualified"
                % _lit(row["title"])
            )
            row["touched"] = [r["qualified"] for r in cur.fetchall()]
    return rows


def render_similar(query: str, tasks: list[dict]) -> str:
    """Plain-text rendering of ``similar_tasks`` output, for an agent prompt."""
    if not tasks:
        return f"No past tasks similar to: {query}"
    lines = [f"Past tasks similar to: {query}"]
    for task in tasks:
        lines.append(
            f"- {task['title']} (outcome: {task['outcome'] or '-'}) "
            f"[rrf={task['rrf']:.4f}]"
        )
        if task["touched"]:
            lines.append(f"  touched: {', '.join(task['touched'])}")
    return "\n".join(lines)
