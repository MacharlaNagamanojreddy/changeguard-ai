"""CI evidence: coverage reports, JUnit results and test-to-code links."""

import posixpath

import networkx as nx
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from app.analysis.diff_analyzer import is_runnable_test


class EvidenceError(ValueError):
    """An uploaded report could not be read."""


def _xml(content: bytes):
    try:
        return ElementTree.fromstring(content)
    except (ElementTree.ParseError, DefusedXmlException) as error:
        raise EvidenceError("The file is not valid or safe XML.") from error


def parse_coverage(content: bytes) -> dict[str, dict[str, list[int]]]:
    """Read LCOV or Cobertura XML into {file: {covered: [...], missed: [...]}}."""
    hits: dict[str, dict[int, int]] = {}
    head = content.lstrip()[:3]
    if head.startswith((b"TN:", b"SF:")):
        current = None
        for line in content.decode("utf-8", "replace").splitlines():
            if line.startswith("SF:"):
                current = hits.setdefault(line[3:].strip(), {})
            elif line.startswith("DA:") and current is not None:
                try:
                    number, count = line[3:].split(",")[:2]
                    current[int(number)] = max(current.get(int(number), 0), int(count))
                except ValueError as error:
                    raise EvidenceError("Malformed LCOV data line.") from error
    else:
        root = _xml(content)
        if root.tag != "coverage":
            raise EvidenceError("Expected a Cobertura XML or LCOV coverage report.")
        for element in root.iter("class"):
            lines = hits.setdefault(element.get("filename", ""), {})
            for line in element.iter("line"):
                try:
                    number, count = int(line.get("number")), int(line.get("hits"))
                except (TypeError, ValueError) as error:
                    raise EvidenceError("Malformed Cobertura line element.") from error
                lines[number] = max(lines.get(number, 0), count)
    if not hits:
        raise EvidenceError("The coverage report lists no files.")
    return {
        path: {
            "covered": sorted(n for n, count in lines.items() if count > 0),
            "missed": sorted(n for n, count in lines.items() if count == 0),
        }
        for path, lines in hits.items()
    }


def parse_junit(content: bytes) -> dict:
    root = _xml(content)
    if root.tag not in {"testsuite", "testsuites"}:
        raise EvidenceError("Expected a JUnit XML report.")
    total = skipped = 0
    failed = []
    for case in root.iter("testcase"):
        total += 1
        if case.find("skipped") is not None:
            skipped += 1
        elif case.find("failure") is not None or case.find("error") is not None:
            failed.append(
                {
                    "name": case.get("name", ""),
                    "classname": case.get("classname", ""),
                    "file": case.get("file", ""),
                }
            )
    if total == 0:
        raise EvidenceError("The JUnit report contains no test cases.")
    return {"total": total, "skipped": skipped, "failed": failed}


def match_report_path(path: str, report: dict) -> str | None:
    """Find the report entry for a repository path.

    Reports may use absolute paths or paths relative to a package directory.
    An ambiguous match counts as no match.
    """
    normalized = {name.replace("\\", "/").removeprefix("./"): name for name in report}
    if path in normalized:
        return normalized[path]
    matches = [
        original
        for name, original in normalized.items()
        if name.endswith("/" + path) or path.endswith("/" + name)
    ]
    return matches[0] if len(matches) == 1 else None


def related_tests(graph: nx.DiGraph, changed: list[str], max_depth: int = 3) -> dict[str, list]:
    """Test files that import a changed file, nearest first.

    Files linked by naming convention (tests/test_tokens.py for auth/tokens.py)
    rank ahead of everything else. conftest.py and other helpers are not listed.
    """
    related: dict[str, set[str]] = {}
    distance: dict[str, int] = {}

    def link(test: str, source: str, steps: int) -> None:
        if not is_runnable_test(test):
            return
        related.setdefault(test, set()).add(source)
        distance[test] = min(steps, distance.get(test, steps))

    for source in changed:
        if source not in graph:
            continue
        reached = nx.single_source_shortest_path_length(
            graph.reverse(copy=False), source, cutoff=max_depth
        )
        for node, steps in reached.items():
            if node != source:
                link(node, source, steps)
        stem = posixpath.splitext(posixpath.basename(source))[0]
        names = {f"test_{stem}.py", f"{stem}_test.py"} | {
            f"{stem}.{kind}.{ext}" for kind in ("test", "spec") for ext in ("ts", "tsx", "js")
        }
        for node in graph.nodes:
            if posixpath.basename(node) in names:
                link(node, source, 0)
    return {test: sorted(related[test]) for test in sorted(related, key=lambda t: (distance[t], t))}


def relevant_failures(junit: dict, related: dict[str, list], changed_tests: list[str]) -> list:
    """Failures that belong to a test file linked to this change."""
    files = [*related, *changed_tests]
    modules = {posixpath.splitext(f)[0].replace("/", "."): f for f in files}
    relevant = []
    for failure in junit["failed"]:
        location = failure["file"].replace("\\", "/").removeprefix("./")
        classname = failure["classname"]
        match = next((f for f in files if location and f.endswith(location)), None)
        if match is None:
            match = next(
                (
                    file
                    for module, file in modules.items()
                    if classname == module
                    or classname.startswith(module + ".")
                    or module.endswith("." + classname)
                ),
                None,
            )
        if match:
            relevant.append({**failure, "test_file": match})
    return relevant
