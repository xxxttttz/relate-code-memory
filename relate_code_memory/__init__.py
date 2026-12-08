"""relate-code-memory: code-graph memory for coding agents, backed by Relate.

v1 (2026-12-07): parse a Python repo with `ast`, build a graph of
File / Function / Module nodes and DEFINES / CALLS / IMPORTS edges,
store it in an embedded Relate database (no server, one directory store).
"""
