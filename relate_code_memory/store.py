"""Write the parsed code graph into Relate and query it.

Relate Python API (relate-db 1.5.0, verified 2026-12-07):
    db = relate.connect(path)      # ":memory:" or a directory store path
    cur = db.cursor()
    cur.execute("CYPHER ...")      # returns dict rows via cur.fetchall()

v1 uses literal values with Cypher escaping (identifiers come from `ast`,
so they are code identifiers, but file paths can contain quotes/spaces).

One writing process per store: every connection is closed before the
next one opens (see `_db`), otherwise Relate raises "storage locked".
"""

from __future__ import annotations

from contextlib import contextmanager

import relate

from .embeddings import DIM, embed_text
from .importer import FileInfo, parse_repo, resolve_calls


def _lit(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


@contextmanager
def _db(db_path: str):
    db = relate.connect(db_path)
    try:
        yield db
    finally:
        db.close()


def function_text(fn) -> str:
    """Searchable text for a function: qualified name + file + docstring."""
    return " ".join(part for part in (fn.qualified, fn.file, fn.doc) if part)


def ensure_indexes(db_path: str) -> None:
    """Create the vector + full-text indexes (idempotent)."""
    with _db(db_path) as db:
        cur = db.cursor()
        cur.execute(
            "CREATE VECTOR INDEX function_embedding IF NOT EXISTS "
            "FOR (f:Function) ON (f.embedding) "
            "OPTIONS {indexConfig: {`vector.dimensions`: %d, "
            "`vector.similarity_function`: 'cosine'}}" % DIM
        )
        cur.execute(
            "CREATE FULLTEXT INDEX function_text IF NOT EXISTS "
            "FOR (f:Function) ON EACH [f.text]"
        )
        db.commit() if hasattr(db, "commit") else None


def build_graph(db_path: str, repo_root: str) -> dict[str, int]:
    """Parse repo_root and (re)build the graph in the Relate store at db_path.

    Returns counts: files, functions, modules, calls, imports.
    """
    files = parse_repo(repo_root)
    resolved = resolve_calls(files)

    with _db(db_path) as db:
        cur = db.cursor()
        # start clean: drop everything from a previous import of the same store
        cur.execute("MATCH (n) DETACH DELETE n")

        counts = {"files": 0, "functions": 0, "modules": 0, "calls": 0, "imports": 0}
        for f in files:
            counts["files"] += 1
            cur.execute(
                f"CREATE (:File {{path: {_lit(f.path)}, name: {_lit(f.path.split('/')[-1])}}})"
            )
            for fn in f.functions:
                counts["functions"] += 1
                cur.execute(
                    "CREATE (:Function {name: %s, qualified: %s, file: %s, line: %d, text: %s})"
                    % (_lit(fn.name), _lit(fn.qualified), _lit(fn.file), fn.line,
                       _lit(function_text(fn)))
                )
                # typed vector property (SET with a parameter list; the engine
                # turns it into vector([...], DIM, FLOAT32))
                cur.execute(
                    "MATCH (fn:Function {qualified: $q}) "
                    "SET fn.embedding = vector($v, %d, FLOAT32)" % DIM,
                    {"q": fn.qualified, "v": embed_text(function_text(fn))},
                )
                cur.execute(
                    "MATCH (fl:File {path: %s}), (fn:Function {qualified: %s}) "
                    "CREATE (fl)-[:DEFINES]->(fn)"
                    % (_lit(f.path), _lit(fn.qualified))
                )
            for mod in f.imports:
                counts["imports"] += 1
                internal = any(
                    other.path.replace("/", ".").removesuffix(".py").split(".")[0] == mod
                    or other.path.removesuffix(".py") == mod
                    for other in files
                )
                cur.execute(
                    "MERGE (:Module {name: %s, internal: %s})"
                    % (_lit(mod), "true" if internal else "false")
                )
                counts["modules"] = counts["modules"]  # counted below via query
                cur.execute(
                    "MATCH (fl:File {path: %s}), (m:Module {name: %s}) "
                    "CREATE (fl)-[:IMPORTS]->(m)" % (_lit(f.path), _lit(mod))
                )
        for caller, callees in resolved.items():
            for callee in callees:
                counts["calls"] += 1
                cur.execute(
                    "MATCH (a:Function {qualified: %s}), (b:Function {qualified: %s}) "
                    "CREATE (a)-[:CALLS]->(b)" % (_lit(caller), _lit(callee))
                )

        cur.execute("MATCH (m:Module) RETURN count(m) AS c")
        counts["modules"] = cur.fetchall()[0]["c"]
        db.commit() if hasattr(db, "commit") else None

    ensure_indexes(db_path)
    return counts


def neighbourhood(db_path: str, qualified: str, depth: int = 1) -> dict:
    """Return a function's call neighbourhood: who it calls + who calls it.

    depth=1 is direct callers/callees; depth=2 also includes their neighbours.
    """
    depth = max(1, min(int(depth), 2))
    with _db(db_path) as db:
        cur = db.cursor()
        cur.execute(
            "MATCH (f:Function {qualified: %s}) RETURN f.name AS name, f.file AS file, f.line AS line"
            % _lit(qualified)
        )
        self_row = cur.fetchall()
        cur.execute(
            "MATCH (f:Function {qualified: %s})-[:CALLS*1..%d]->(g:Function) "
            "RETURN DISTINCT g.qualified AS qualified, g.file AS file" % (_lit(qualified), depth)
        )
        callees = cur.fetchall()
        cur.execute(
            "MATCH (g:Function)-[:CALLS*1..%d]->(f:Function {qualified: %s}) "
            "RETURN DISTINCT g.qualified AS qualified, g.file AS file" % (depth, _lit(qualified))
        )
        callers = cur.fetchall()
    return {"function": self_row[0] if self_row else None,
            "calls": callees, "called_by": callers}


def stats(db_path: str) -> dict[str, int]:
    with _db(db_path) as db:
        cur = db.cursor()
        out = {}
        for label in ("File", "Function", "Module"):
            cur.execute(f"MATCH (n:{label}) RETURN count(n) AS c")
            out[label.lower() + "s"] = cur.fetchall()[0]["c"]
        for rel in ("DEFINES", "CALLS", "IMPORTS"):
            cur.execute(f"MATCH ()-[r:{rel}]->() RETURN count(r) AS c")
            out[rel.lower()] = cur.fetchall()[0]["c"]
    return out
