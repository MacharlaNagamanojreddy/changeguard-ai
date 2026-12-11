"""Turn analysis findings into the six 0-100 risk components.

Each function returns (value or None, reason). None means the evidence needed
to measure the component is absent.
"""

import fnmatch
import math

CRITICALITY = {
    "authentication": 90,
    "payments": 90,
    "database": 80,
    "api": 60,
    "dependencies": 55,
    "configuration": 50,
    "ci": 45,
    "code": 30,
    "tests": 10,
    "documentation": 0,
}
LOCK_FILES = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "uv.lock", "poetry.lock")


def clamp(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 2)


def complexity(source_files: list[dict], unsupported: list[str]):
    if unsupported:
        return None, f"Complexity cannot be measured for {', '.join(unsupported[:3])}."
    unparsed = [f["path"] for f in source_files if f["parse_error"] or f["no_patch"]]
    if unparsed:
        return None, f"Could not parse or diff {', '.join(unparsed[:3])}."
    symbols = [(s, f["path"]) for f in source_files for s in f["symbols"] if s["kind"] != "class"]
    if not symbols:
        return 0.0, "No functions were changed."
    worst, path = max(symbols, key=lambda item: (item[0]["complexity"], item[1], item[0]["name"]))
    return (
        clamp((worst["complexity"] - 1) / 19 * 100),
        (
            f"Most complex changed function: {worst['name']} in {path} "
            f"(cyclomatic complexity {worst['complexity']})."
        ),
    )


def dependency(dependents: dict[str, dict], snapshot_complete: bool, untraceable: list[str],
               has_source: bool, unsupported: list[str]):  # fmt: skip
    if unsupported:
        return None, "The import graph does not cover the language of some changed files."
    if not has_source:
        if untraceable:
            return None, f"Imports cannot show what depends on {', '.join(untraceable[:3])}."
        return 0.0, "No source code was changed."
    if not snapshot_complete:
        return None, "A complete repository snapshot was not available."
    weighted = sum(0.5 ** (info["depth"] - 1) for info in dependents.values())
    direct = sum(info["depth"] == 1 for info in dependents.values())
    return (
        clamp(100 * (1 - math.exp(-weighted / 6))),
        f"{len(dependents)} non-test file(s) depend on the changed code, {direct} directly.",
    )


def testing(has_source: bool, untraceable: list[str], coverage: dict, failures: list):
    if failures:
        return 100.0, f"{len(failures)} related test(s) failed."
    if not has_source:
        if untraceable:
            return None, "There is no way to measure test coverage of the changed files."
        return 0.0, "No source code was changed."
    if not coverage["available"]:
        return None, "No coverage report was provided for this commit."
    if not coverage["total"]:
        return None, "The coverage report has no executable lines for the changed code."
    return (
        clamp(100 - coverage["percent"]),
        f"{coverage['covered']} of {coverage['total']} changed executable lines are covered.",
    )


def history(summary: dict, paths: list[str]):
    files = summary["files"]
    incidents = {i["id"] for f in files.values() for i in f["incidents"]}
    if not summary["available"] and not incidents:
        return None, "Commit history was not available."
    most_fixes = max((f["fixes"] for f in files.values()), default=0)
    return (
        clamp(20 * most_fixes + 30 * len(incidents)),
        (
            f"Up to {most_fixes} earlier fix commit(s) in one changed file; "
            f"{len(incidents)} linked incident(s)."
        ),
    )


def criticality(changed: list[dict], critical_paths: list[str]):
    best, reason = 0, "Only documentation was changed."
    for file in changed:
        for pattern in critical_paths:
            if fnmatch.fnmatch(file["path"], pattern):
                return 100.0, f"{file['path']} matches the critical path rule '{pattern}'."
        for change_type in file["types"]:
            if CRITICALITY[change_type] > best:
                best = CRITICALITY[change_type]
                reason = f"{file['path']} is classified as {change_type}."
    return float(best), reason


def size(changed: list[dict]):
    counted = [f for f in changed if not f["path"].endswith(LOCK_FILES)]
    lines = sum(f["additions"] + f["deletions"] for f in counted)
    return (
        clamp(max(lines / 6, len(counted) * 4)),
        f"{lines} changed lines in {len(counted)} file(s), lock files excluded.",
    )
