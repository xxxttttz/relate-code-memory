import relate

db = relate.connect(":memory:")
cur = db.cursor()
cur.execute(
    "CREATE (a:Function {name: 'load_corpus', file: 'rag.py'})"
    "-[:CALLS]->(b:Function {name: 'chunk', file: 'rag.py'}) "
    "RETURN a.name, b.name"
)
print("create+return:", cur.fetchall())
cur.execute("MATCH (f:Function)-[:CALLS]->(g:Function) RETURN f.name, g.name")
print("match:", cur.fetchall())
cur.execute("MATCH (n) RETURN count(n)")
print("node count:", cur.fetchall())
