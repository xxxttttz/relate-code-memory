# relate-code-memory

Code-graph memory for coding agents, backed by [Relate by Neo4j](https://relatedb.ai) — an embedded, in-memory property-graph engine (Rust, Cypher 25, no server to deploy).

**Built for the Relate by Neo4j Hackathon** (Devpost, theme "Context, Connected", submissions close 2026-12-11 18:00 PST = 2026-12-12 10:00 Beijing). This is a new project started 2026-12-07; it reuses no pre-existing project code — the example repo it imports (`examples/sample_repo/`, written for this demo) is only demo input data, not project code, so a clean clone runs end to end.

## The idea

Coding agents that only do BM25/text retrieval can't see implicit coupling: which functions change together, what a function's call neighbourhood is, what a task touched last time. `relate-code-memory` parses a repo into a graph and stores it in Relate:

- **Import** — parse a Python repo with stdlib `ast`: `File` / `Function` / `Module` nodes, `DEFINES` / `CALLS` / `IMPORTS` edges.
- **Query** — ask for a function's call neighbourhood (callers + callees) instead of guessing from text search.
- **Remember** — write back "task → changed functions → outcome" so the next similar task can look it up (see below).

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# hello-world: in-memory Relate, one Cypher query
python examples/hello_relate.py

# import the bundled example repo into ./graph
python import_repo.py examples/sample_repo --show rag.answer
```

Expected output:

```
imported examples/sample_repo -> graph
counts: {'files': 3, 'functions': 11, 'modules': 4, 'calls': 8, 'imports': 5}
stats: {'files': 3, 'functions': 11, 'modules': 4, 'defines': 11, 'calls': 8, 'imports': 5}

neighbourhood of rag.answer:
  self: {'name': 'answer', 'file': 'rag.py', 'line': 37}
  calls: ['rag.retrieve_chunks', 'rag.format_answer']
  called_by: ['test_rag.test_answer_end_to_end', 'test_rag.test_answer_says_dont_know_when_no_evidence']
```

(Call chains show up throughout, e.g. `fake_embed.embed` → `fake_embed._seed`, `fake_embed._center`.)

## Import your own repo

```bash
python import_repo.py /path/to/your/repo --db graph --show your_module.some_function
```

- Only `.py` files are parsed (v1); `.venv`, `.git`, `__pycache__` are skipped.
- The store is a Relate directory store at `./graph` (WAL + Parquet snapshots). Re-running the import rebuilds it from scratch.
- No API keys are needed for v1. If a later step adds a paid LLM, put the key in `.env` (git-ignored) — never commit a real key.

## Layout

```
relate-code-memory/
├── import_repo.py              # CLI: import a repo, show a neighbourhood
├── query_repo.py               # CLI: ask the graph (hybrid search + context)
├── sessions.py                 # CLI: record a task / recall similar past tasks
├── visualize_graph.py          # optional interactive CALLS + TOUCHED graph view
├── demo.sh                     # scripted end-to-end demo (import → ask → remember → recall)
├── relate_code_memory/
│   ├── importer.py             # ast parsing -> File/Function/Module + edges
│   ├── embeddings.py           # deterministic hashed-token embedding (placeholder)
│   ├── retrieval.py            # hybrid search (RRF) + agent_context()
│   ├── sessions.py             # Task nodes + TOUCHED edges + similar-task search
│   └── store.py                # write graph to Relate, query helpers, indexes
├── tests/test_retrieval.py     # 6 unittest tests for retrieval + context
├── tests/test_sessions.py      # 5 unittest tests for session writeback
├── examples/hello_relate.py    # minimal Relate hello-world
├── examples/sample_repo/        # bundled demo input repo (3 files)
├── requirements.txt
└── NOTES.md                    # build log (what was done, problems hit)
```

## Query — hybrid retrieval + neighbourhood context

```bash
python query_repo.py "answer a question" --k 5
```

Runs a vector search (cosine over a 64-dim embedding on each function)
and a full-text search (BM25 over name + file + docstring) in Relate,
fuses the two ranked lists with reciprocal rank fusion, and expands
each hit to its call neighbourhood — callers + callees — the connected
context BM25 alone cannot see. Example output:

```
Relevant functions for: answer a question
- rag.answer (rag.py:37) [vector_rank=1, fulltext_rank=1, rrf=0.0328]
  calls: rag.retrieve_chunks, rag.format_answer
  called_by: test_rag.test_answer_end_to_end, test_rag.test_answer_says_dont_know_when_no_evidence
```

The default embedding is a deterministic hashed-token vector (no model,
no key — see `relate_code_memory/embeddings.py`); pass your own
`embed(text)` callable to `retrieval.agent_context(..., embed=...)` to
use a real embedding model. In code:

```python
from relate_code_memory.retrieval import agent_context, render_context
ctx = agent_context("graph", "where is retrieval implemented?", k=5)
print(render_context(ctx))  # plain text, ready to paste into a prompt
```

## Remember — session writeback

After a task finishes, record what it touched and how it ended; the
next similar task starts from that memory instead of from scratch:

```bash
python sessions.py record "implement rag.answer" \
  --touched rag.answer,test_rag.test_answer_end_to_end \
  --outcome "6 tests pass"

python sessions.py similar "answer a question" --k 3
```

Example output:

```
Past tasks similar to: answer a question
- implement rag.answer (outcome: 6 tests pass) [rrf=0.0328]
  touched: rag.answer, test_rag.test_answer_end_to_end
```

Tasks are `Task` nodes with `TOUCHED` edges to the functions they
changed, found with the same RRF hybrid search as function retrieval
(vector + full-text indexes over Task nodes). A name that matches no
function in the graph is reported and skipped, not fatal. In code:

```python
from relate_code_memory.sessions import record_task, similar_tasks
record_task("graph", "implement rag.answer",
            ["rag.answer", "test_rag.test_answer_end_to_end"],
            outcome="6 tests pass")
similar_tasks("graph", "answer a question", k=3)
```

One limit: re-running `import_repo.py` rebuilds the graph from scratch
and wipes recorded tasks — import first, record after.

## Optional graph view

The CLI is the product surface, but the same Relate store can also be
opened as an interactive graph. This optional view uses Neo4j's
`neo4j-viz` package and shows function `CALLS` edges together with task
`TOUCHED` edges:

```bash
pip install neo4j-viz
python visualize_graph.py
# open graph.html in a browser
```

For the bundled demo after both tasks are recorded, the focused view
contains 11 nodes and 12 relationships.

## Demo

```bash
./demo.sh   # import → ask → recall (empty) → record → recall (remembers) → second task
```

## Status

- 2026-12-07 (night 1): scaffold + Relate hello-world + importer v1 working. See NOTES.md.
- 2026-12-08 (step 2): hybrid retrieval + agent query interface working, 6/6 tests green, **go/no-go: GO**. See NOTES.md.
- 2026-12-08 (step 3, done a day early): session writeback + demo script working, 11/11 tests green. See NOTES.md.
- Next: README polish + 2-min demo video (12-10); submit (12-11).
