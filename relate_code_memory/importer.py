"""Parse a Python repo into a code graph (stdlib `ast` only, no execution).

Graph model (v1):
    (File)-[:DEFINES]->(Function)
    (File)-[:IMPORTS]->(Module)          # imported module, internal or external
    (Function)-[:CALLS]->(Function)      # only when the callee is defined
                                         # somewhere in the same repo
    (Function)-[:CALLS_EXTERNAL]->(Module)  # calls into an imported module,
                                             # e.g. np.array -> Module numpy

Nodes carry: File{path, name}, Function{name, qualified, file, line},
Module{name, internal: bool}.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class FunctionInfo:
    name: str
    qualified: str  # e.g. "rag.load_corpus" or "TestClass.test_x"
    file: str       # repo-relative path
    line: int
    calls: list[str] = field(default_factory=list)  # callee names as written
    doc: str = ""   # first line of the docstring, if any (for retrieval text)


@dataclass
class FileInfo:
    path: str  # repo-relative
    functions: list[FunctionInfo] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)  # top-level module names


class _Visitor(ast.NodeVisitor):
    def __init__(self, rel_path: str, module: str):
        self.rel_path = rel_path
        self.module = module
        self.functions: list[FunctionInfo] = []
        self.imports: list[str] = []
        self._class_stack: list[str] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._class_stack.append(node.name)
        self.generic_visit(node)
        self._class_stack.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        prefix = ".".join([self.module, *self._class_stack]) if self._class_stack else self.module
        qualified = f"{prefix}.{node.name}"
        docstring = ast.get_docstring(node) or ""
        info = FunctionInfo(
            name=node.name,
            qualified=qualified,
            file=self.rel_path,
            line=node.lineno,
            doc=docstring.splitlines()[0] if docstring else "",
        )
        # collect direct calls inside this function body
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                callee = _callee_name(child.func)
                if callee:
                    info.calls.append(callee)
        self.functions.append(info)
        self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append(alias.name.split(".")[0])

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module:
            self.imports.append(node.module.split(".")[0])


def _callee_name(func: ast.expr) -> str | None:
    """Return the dotted name of a call target, e.g. 'chunk_doc' or 'np.array'."""
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        base = _callee_name(func.value)
        return f"{base}.{func.attr}" if base else func.attr
    return None


def parse_repo(repo_root: str | Path) -> list[FileInfo]:
    """Parse every .py file under repo_root (skips venv/.git/__pycache__)."""
    root = Path(repo_root)
    if not root.is_dir():
        raise FileNotFoundError(f"repo path does not exist: {root}")
    files: list[FileInfo] = []
    for py in sorted(root.rglob("*.py")):
        rel = py.relative_to(root)
        if any(part in (".venv", "venv", ".git", "__pycache__", "node_modules")
               for part in rel.parts):
            continue
        module = rel.with_suffix("").as_posix().replace("/", ".")
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        visitor = _Visitor(str(rel), module)
        visitor.visit(tree)
        files.append(FileInfo(path=str(rel), functions=visitor.functions,
                              imports=sorted(set(visitor.imports))))
    return files


def resolve_calls(files: list[FileInfo]) -> dict[str, list[str]]:
    """Map each function qualified name -> qualified names it calls (repo-internal).

    Resolution is by bare function name first (handles `from x import f` style
    and same-file calls); `module.func` style is matched against the qualified
    name's suffix.
    """
    by_name: dict[str, list[str]] = {}
    by_qualified: dict[str, str] = {}
    for f in files:
        for fn in f.functions:
            by_name.setdefault(fn.name, []).append(fn.qualified)
            by_qualified[fn.qualified] = fn.qualified
    resolved: dict[str, list[str]] = {}
    for f in files:
        for fn in f.functions:
            targets: list[str] = []
            for callee in fn.calls:
                if callee in by_name:
                    targets.extend(by_name[callee])
                elif callee in by_qualified:
                    targets.append(by_qualified[callee])
                else:
                    # dotted form like "rag.load_corpus": match on suffix
                    suffix_matches = [q for q in by_qualified if q.endswith("." + callee)]
                    targets.extend(suffix_matches)
            resolved[fn.qualified] = sorted(set(targets))
    return resolved
