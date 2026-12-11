"""File-level import graph and reverse-dependency impact.

An edge A -> B means "A imports B". Changing B can affect everything that
reaches B, so impact walks the edges backwards.
"""

import posixpath
from collections import defaultdict

import networkx as nx

from app.analysis.code_parser import Import, ParsedFile

JS_RESOLUTION = ["", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
                 "/index.ts", "/index.tsx", "/index.js", "/index.jsx"]  # fmt: skip


def _python_module_index(paths: set[str]) -> dict[str, list[str]]:
    """Map importable module names to files, trying every plausible source root."""
    packages = {posixpath.dirname(p) for p in paths if posixpath.basename(p) == "__init__.py"}
    roots = {""}
    for package in packages:
        # "" is the repository root, whose parent is itself.
        while package and package in packages:
            package = posixpath.dirname(package)
        roots.add(package)
    if any(p.startswith("src/") for p in paths):
        roots.add("src")

    index: dict[str, list[str]] = defaultdict(list)
    for path in sorted(paths):
        for root in roots:
            prefix = f"{root}/" if root else ""
            if not path.startswith(prefix):
                continue
            module = path[len(prefix) : -len(".py")].replace("/", ".")
            module = module.removesuffix(".__init__")
            if path not in index[module]:
                index[module].append(path)
    return index


def _closest(importer: str, candidates: list[str]) -> str:
    """When two files share a module name, prefer the one nearest the importer."""
    return max(candidates, key=lambda c: len(posixpath.commonprefix([importer, c])))


def _resolve_python(
    importer: str, item: Import, index: dict[str, list[str]], paths: set[str]
) -> list[tuple[str, set[str]]]:
    def module_file(base: str) -> str | None:
        for candidate in (f"{base}.py", posixpath.join(base, "__init__.py")):
            if candidate in paths:
                return candidate
        return None

    def lookup(module: str) -> str | None:
        if item.level:
            directory = posixpath.dirname(importer)
            for _ in range(item.level - 1):
                directory = posixpath.dirname(directory)
            return module_file(
                posixpath.join(directory, *module.split(".")) if module else directory
            )
        if module in index:
            return _closest(importer, index[module])
        # Scripts that import a sibling file without being in a package.
        return module_file(posixpath.join(posixpath.dirname(importer), *module.split(".")))

    found: list[tuple[str, set[str]]] = []
    plain_names: set[str] = set()
    for name in item.names:
        submodule = lookup(f"{item.module}.{name}" if item.module else name)
        if submodule:
            found.append((submodule, set()))
        else:
            plain_names.add(name)
    if plain_names or not item.names:
        target = lookup(item.module)
        if target:
            found.append((target, plain_names))
    return found


def _resolve_javascript(importer: str, item: Import, paths: set[str]) -> list[tuple[str, set[str]]]:
    spec = item.module
    if spec.startswith("."):
        bases = [posixpath.normpath(posixpath.join(posixpath.dirname(importer), spec))]
    elif spec.startswith(("@/", "~/")):
        # Common path alias for the project or its src directory.
        parts = importer.split("/")[:-1]
        bases = [
            posixpath.join(*parts[:depth], folder, spec[2:])
            for depth in range(len(parts), -1, -1)
            for folder in ("", "src")
        ]
    else:
        return []  # external package
    for base in bases:
        candidates = [base + suffix for suffix in JS_RESOLUTION]
        if base.endswith(".js"):  # TypeScript ESM imports name the compiled file
            candidates += [base[:-3] + ".ts", base[:-3] + ".tsx"]
        for candidate in candidates:
            if candidate in paths:
                return [(candidate, set(item.names))]
    return []


def build_graph(parsed: dict[str, ParsedFile]) -> nx.DiGraph:
    paths = set(parsed)
    python_index = _python_module_index({p for p in paths if p.endswith(".py")})
    graph = nx.DiGraph()
    graph.add_nodes_from(sorted(paths))
    for path in sorted(paths):
        source = parsed[path]
        for item in source.imports:
            if source.language == "python":
                targets = _resolve_python(path, item, python_index, paths)
            else:
                targets = _resolve_javascript(path, item, paths)
            for target, names in targets:
                if target == path:
                    continue
                if not graph.has_edge(path, target):
                    graph.add_edge(path, target, names=set(), whole_module=False)
                edge = graph.edges[path, target]
                edge["names"] |= names
                edge["whole_module"] |= not names
    return graph


def impact(graph: nx.DiGraph, changed: dict[str, set[str]], max_depth: int = 3) -> dict[str, dict]:
    """Files depending on the changed files, with the shortest distance to each.

    `changed` maps a path to the top-level names changed in it.
    """
    reached: dict[str, dict] = {}
    frontier = sorted(path for path in changed if path in graph)
    seen = set(frontier)
    for depth in range(1, max_depth + 1):
        next_frontier = []
        for target in frontier:
            for dependent in sorted(graph.predecessors(target)):
                if dependent in changed:
                    continue
                if dependent not in seen:
                    seen.add(dependent)
                    next_frontier.append(dependent)
                    reached[dependent] = {"depth": depth, "via": target, "uses": []}
                if depth == 1:
                    used = graph.edges[dependent, target]["names"] & changed[target]
                    reached[dependent]["uses"] = sorted({*reached[dependent]["uses"], *used})
        frontier = next_frontier
    return reached
