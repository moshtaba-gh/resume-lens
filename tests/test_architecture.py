"""Architecture rules from the spine (AD-1, AD-5, AD-13), checked with `ast`."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

import resume_lens

SRC = Path(resume_lens.__file__).resolve().parent
PACKAGE = "resume_lens"

PARSER_MODULES = frozenset({"pdfplumber", "pdfminer", "pypdfium2", "docx"})
FORBIDDEN_EVERYWHERE = frozenset({"fitz", "pymupdf"})

ALL = "*"

# "May import" map from the spine, keyed by top-level owner (package or module name).
MAY_IMPORT: dict[str, frozenset[str]] = {
    "api": frozenset({ALL}),
    "__init__": frozenset({"api", "report"}),
    "model": frozenset(),
    "read": frozenset({"model", "rules"}),
    "layout": frozenset({"model", "rules"}),
    "sections": frozenset({"model", "rules"}),
    "fields": frozenset({"model", "rules"}),
    "scoring": frozenset({"model", "rules"}),
    "report": frozenset({"model", "rules"}),
    "job": frozenset({"model", "lexicon", "rules"}),
    "skills": frozenset({"model", "lexicon", "rules"}),
    "lexicon": frozenset({"rules"}),
    "rules": frozenset(),
}


@dataclass(frozen=True, slots=True)
class Edge:
    owner: str
    target: str
    path: Path
    module: str


def _owner_of(path: Path) -> str:
    relative = path.relative_to(SRC)
    if len(relative.parts) == 1:
        return "__init__" if relative.name == "__init__.py" else relative.stem
    return relative.parts[0]


def _package_parts(path: Path) -> list[str]:
    relative = path.relative_to(SRC).with_suffix("")
    parts = [PACKAGE, *relative.parts]
    if path.name == "__init__.py":
        return parts[:-1] if len(parts) > 1 else parts
    return parts[:-1]


def _absolute_name(node: ast.ImportFrom, path: Path) -> str:
    if node.level == 0:
        return node.module or ""
    base = _package_parts(path)
    base = base[: len(base) - (node.level - 1)]
    return ".".join([*base, *([node.module] if node.module else [])])


def _module_files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def _edges() -> list[Edge]:
    edges: list[Edge] = []
    for path in _module_files():
        owner = _owner_of(path)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                absolute = _absolute_name(node, path)
                if absolute == PACKAGE:
                    names = [f"{PACKAGE}.{alias.name}" for alias in node.names]
                elif absolute.startswith(PACKAGE + "."):
                    names = [absolute]
            for name in names:
                parts = name.split(".")
                if parts[0] != PACKAGE or len(parts) < 2:
                    continue
                edges.append(Edge(owner, parts[1], path, name))
    return edges


def _external_imports() -> list[tuple[Path, str]]:
    found: list[tuple[Path, str]] = []
    for path in _module_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.extend((path, alias.name) for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.append((path, node.module))
    return found


def test_source_tree_is_scanned() -> None:
    files = _module_files()
    assert any(p.name == "api.py" for p in files)
    assert any(p.parent.name == "read" for p in files)


def test_parsers_are_imported_only_inside_read() -> None:
    read_dir = SRC / "read"
    violations: list[str] = []
    for path, module in _external_imports():
        top = module.split(".")[0]
        if top in PARSER_MODULES and read_dir not in path.parents:
            violations.append(f"{path.relative_to(SRC)} imports {module}")
    assert violations == []


def test_pymupdf_is_never_imported() -> None:
    violations = [
        f"{path.relative_to(SRC)} imports {module}"
        for path, module in _external_imports()
        if module.split(".")[0] in FORBIDDEN_EVERYWHERE
    ]
    assert violations == []


def test_may_import_graph_holds() -> None:
    violations: list[str] = []
    for edge in _edges():
        allowed = MAY_IMPORT.get(edge.owner)
        if allowed is None:
            violations.append(f"unknown owner {edge.owner} in {edge.path.relative_to(SRC)}")
            continue
        if ALL in allowed or edge.target == edge.owner or edge.target in allowed:
            continue
        violations.append(f"{edge.owner} imports {edge.module} ({edge.path.relative_to(SRC)})")
    assert violations == []


def test_graph_check_sees_real_edges() -> None:
    # Guard against a vacuous pass: the scanner must find the spine's real edges.
    seen = {(edge.owner, edge.target) for edge in _edges()}
    assert ("api", "report") in seen
    assert ("report", "rules") in seen
    assert ("job", "lexicon") in seen
    assert ("skills", "lexicon") in seen
