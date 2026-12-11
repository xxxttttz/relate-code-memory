# Submission pack — relate-code-memory

Prepared 2026-12-08, ahead of the 12-10 README/video slot. Deadline:
2026-12-12 10:00 Beijing (2026-12-11 18:00 PST). All numbers below are
from actual runs recorded in NOTES.md; tests re-verified 2026-12-08
(11/11 green).

## 2-minute demo video script

Screen: terminal in the project root, `./demo.sh` ready. Narration is
~260 words ≈ 2 minutes at a calm pace. Pause the recording (or let the
output sit) at each `==` banner; the six demo steps map 1:1 to the
script beats.

| Time | On screen | Narration |
|---|---|---|
| 0:00–0:20 | README title / repo tree | "Coding agents search code with text retrieval, but text can't see implicit coupling — which functions call each other, or what a task touched last time. relate-code-memory gives the agent a graph memory, backed by Relate, Neo4j's embedded graph engine. No server, no API key." |
| 0:20–0:45 | demo step 1 (import) | "First, import. We parse a Python repo with the standard-library AST — never executing its code — and write File, Function and Module nodes with DEFINES, CALLS and IMPORTS edges into Relate. This bundled example repo becomes 3 files, 11 functions and 8 call edges. Ask for a neighbourhood and you get callers and callees in one Cypher query." |
| 0:45–1:10 | demo step 2 (query) | "Second, ask. The agent queries in natural language: 'answer a question'. Relate runs a vector search and a BM25 full-text search, fuses them with reciprocal rank fusion, then expands each hit to its call neighbourhood — the connected context text search alone cannot see. rag.answer comes back with the two tests that call it." |
| 1:10–1:40 | demo steps 3–5 (recall → record → recall) | "Third, remember. Before any task is recorded, recall is empty. After the agent finishes, it writes back what it touched and how it ended — a Task node with TOUCHED edges. Ask the same question again, and the graph remembers: the past task, its outcome, and exactly which functions it changed." |
| 1:40–2:00 | demo step 6 + tests | "A second task on embeddings is recalled separately, grouped by topic. Eleven tests cover retrieval and session writeback, all green. The embedding is a deterministic placeholder behind one interface, so a real model drops in with a single parameter. Context, connected — that's relate-code-memory." |

Recording notes:
- Run `./demo.sh` once before recording so the venv and graph are warm;
  the script rebuilds `./graph` fresh each run, so the recorded take
  starts clean.
- Terminal font large enough that `rag.answer` and the rrf scores are
  legible; the two numbers worth zooming on are the import counts
  (3 / 11 / 8) and the before/after recall contrast.

## Devpost text draft

**Tagline:** Code-graph memory for coding agents — import a repo into
Relate, query it with hybrid retrieval, and remember what every task
touched.

**Inspiration.** Coding agents that only do BM25/text retrieval can't
see implicit coupling: which functions change together, what a
function's call neighbourhood is, what a similar task touched last
time. We wanted that connected context in an embedded store an agent
can carry with the repo — Relate's in-process graph engine fits.

**What it does.** Three verbs. *Import*: parse a Python repo with
stdlib `ast` into File/Function/Module nodes and DEFINES/CALLS/IMPORTS
edges in Relate. *Query*: natural-language hybrid search (vector +
BM25 full-text, fused with reciprocal rank fusion) with each hit
expanded to its call neighbourhood, rendered as prompt-ready text.
*Remember*: session writeback — Task nodes with TOUCHED edges record
"task → changed functions → outcome", and similar past tasks are
recalled with the same hybrid search.

**How we built it.** Python 3.12, relate-db (>=1.5.0; fresh install
resolved to 1.6.0 and was verified end to end on 2026-12-09), stdlib only besides
Relate. The importer never executes target code. Embeddings are a
deterministic hashed-token vector behind a single `embed(text)`
interface, so a real embedding model is a one-parameter swap. Demo
input is a small sample repo bundled in `examples/sample_repo/`
(3 files, 11 functions, 8 call edges), so a clean clone runs as-is; 11 unittest tests cover retrieval and session writeback.

**Challenges.** Relate allows one writer process per store — an early
version opened a second connection to build indexes and hit
`storage locked`; fixed by scoping every connection in a context
manager. The full-text index has no stemming, so queries lean on the
vector side and RRF fusion to cover morphological misses.

**Accomplishments.** The full loop — import → ask → recall (empty) →
record → recall (remembers) — runs end to end in one `./demo.sh`, no
network and no API key, with 11/11 tests green.

**What we learned.** Hybrid retrieval inside the graph store removes a
whole moving part: the same engine holds structure, vectors and text,
so neighbourhood expansion is a traversal, not a join across systems.

**What's next.** Real embedding model behind the existing interface;
co-change edges from git history; an MCP server entry point so agents
can query the graph as a tool; more languages than Python.

**Tools and AI use.** Relate capabilities used: the embedded Python
`relate-db` engine with a persistent directory store (`./graph`, WAL +
Parquet snapshots — running `./demo.sh` or `import_repo.py` creates it
for judges to inspect), Cypher neighbourhood traversal, and Relate's
vector and full-text (BM25) indexes, fused with reciprocal rank fusion
in application code. Third-party tools: `relate-db` for the core CLI,
plus optional `neo4j-viz` for the interactive graph view; everything
else is Python 3.12 standard library, and no LLM or paid service (hence
no API key) is needed to run it. AI use: this project was built with
significant assistance from Muse, an AI coding agent, used for
implementation, tests, and documentation under the author's direction;
the author reviewed and verified the result (11/11 tests, clean-clone
demo run).

## Checklist before submitting (12-11)

- [x] Push the repo to GitHub: https://github.com/xxxttttz/relate-code-memory
      (public, pushed 2026-12-08). Put this link in the Devpost submission.
- [x] Add the `relate` topic on the repo page (done 2026-12-08;
      `relate-neo4j-hackathon` added too).
- [ ] Record the 2-minute video from the script above; upload and
      link it. Per the official rules (checked 2026-12-09) the video
      must be the entrant's own work and accessible to judges without
      a login or payment (e.g. an unlisted public link, not a
      login-walled one); third-party music/images need permission.
- [ ] Confirm the Devpost entry exists under the user's account and
      paste the text draft above (adjust wording freely), including
      the "Tools and AI use" paragraph — the rules require a statement
      of Product capabilities, third-party tools, and AI tools, and
      disclosure of significant AI-assisted development.
- [ ] Decide on an open-source license (rules encourage MIT or
      Apache-2.0; the repo currently has no LICENSE file) and, if
      adding one, push it before submitting.
- [x] Clean-clone check (2026-12-08, fresh-venv install added
      2026-12-09): from a copy with no `.venv`/`graph`, a brand-new venv
      + `pip install -r requirements.txt` (resolved relate-db 1.6.0)
      ran `./demo.sh` all six steps and 11/11 tests green (previously
      the demo pointed at a sibling repo outside the clone and silently
      imported 0 files; importer now errors on a missing path).
      Re-run once after final push.
- [ ] Submit on 12-11, keeping 12-12 10:00 Beijing as buffer only.
