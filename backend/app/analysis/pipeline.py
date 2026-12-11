"""Run every analysis stage and produce one JSON-serialisable report.

The output depends only on the inputs: no clocks, randomness or network calls.
"""

from pathlib import PurePosixPath

from app.analysis import code_parser, dependency_engine, history_analyzer, test_analyzer
from app.analysis.diff_analyzer import (
    SOURCE_SUFFIXES,
    UNSUPPORTED_SOURCE,
    changed_lines,
    classify,
    is_test_file,
)
from app.analysis.symbol_extractor import changed_symbols
from app.analysis.types import ChangeSet
from app.risk import feature_extractor as features
from app.risk.scoring_engine import WEIGHTS, score

ENGINE_VERSION = "1.0"
FACTOR_NAMES = {
    "complexity": "Code complexity",
    "dependency": "Dependency impact",
    "testing": "Testing gap",
    "history": "Historical signal",
    "criticality": "Module criticality",
    "size": "Change size",
}
PRIORITY = {"high": 0, "medium": 1, "low": 2}


class _Evidence:
    def __init__(self):
        self.items: list[dict] = []

    def add(self, kind: str, summary: str, file: str | None = None, **data) -> str:
        identifier = f"E{len(self.items) + 1}"
        self.items.append(
            {"id": identifier, "kind": kind, "summary": summary, "file": file, **data}
        )
        return identifier


def _analyze_files(change: ChangeSet, parsed: dict) -> list[dict]:
    results = []
    for file in sorted(change.files, key=lambda f: f.path):
        added, removed = changed_lines(file.patch)
        head = parsed.get(file.path)
        base = None
        if file.base_path in change.base_files:
            base = code_parser.parse(file.base_path, change.base_files[file.base_path])
        results.append(
            {
                "path": file.path,
                "old_path": file.old_path,
                "status": file.status,
                "additions": file.additions,
                "deletions": file.deletions,
                "types": classify(file.path),
                "language": code_parser.language_of(file.path),
                "parse_error": bool(head and head.parse_error),
                "no_patch": file.patch is None and bool(file.additions or file.deletions),
                "symbols": changed_symbols(head, base, added, removed),
                "added_lines": sorted(added),
            }
        )
    return results


def _coverage(sources: list[dict], report: dict | None) -> dict:
    result = {"available": report is not None, "covered": 0, "total": 0, "percent": None,
              "uncovered": {}, "unlisted_files": []}  # fmt: skip
    if report is None:
        return result
    for file in sources:
        entry = test_analyzer.match_report_path(file["path"], report)
        if entry is None:
            result["unlisted_files"].append(file["path"])
            continue
        covered, missed = set(report[entry]["covered"]), set(report[entry]["missed"])
        lines = set(file["added_lines"]) & (covered | missed)
        if not lines:  # e.g. only deletions: measure the functions that changed
            for symbol in file["symbols"]:
                start, end = symbol["lines"]
                lines |= {n for n in covered | missed if start <= n <= end}
        result["covered"] += len(lines & covered)
        result["total"] += len(lines)
        if lines & missed:
            result["uncovered"][file["path"]] = sorted(lines & missed)
    if result["total"]:
        result["percent"] = round(100 * result["covered"] / result["total"], 1)
    return result


def analyze(
    change: ChangeSet,
    coverage: dict | None = None,
    junit: dict | None = None,
    incidents: list[dict] | None = None,
    critical_paths: list[str] | None = None,
) -> dict:
    evidence = _Evidence()

    parsed = {}
    for path, source in sorted((change.head_files or {}).items()):
        result = code_parser.parse(path, source)
        if result:
            parsed[path] = result
    graph = dependency_engine.build_graph(parsed)
    files = _analyze_files(change, parsed)

    # Source files whose behaviour changes. Tests, docs and the like are separate.
    sources, unsupported, untraceable = [], [], []
    for file in files:
        suffix = PurePosixPath(file["path"]).suffix
        if file["types"] in (["documentation"], ["tests"]):
            continue
        if suffix in SOURCE_SUFFIXES:
            sources.append(file)
        elif suffix in UNSUPPORTED_SOURCE:
            unsupported.append(file["path"])
        else:
            untraceable.append(file["path"])
    changed_tests = [f["path"] for f in files if is_test_file(f["path"])]

    # Dependency impact. A removed or renamed file is looked up by its old path,
    # so files still importing it are found as well.
    changed_names = {f["path"]: {s["name"].split(".")[0] for s in f["symbols"]} for f in sources}
    for file in sources:
        old = file["old_path"]
        if old and old not in parsed:
            changed_names[old] = changed_names[file["path"]]
    reached = dependency_engine.impact(graph, changed_names)
    dependents = {p: info for p, info in reached.items() if not is_test_file(p)}

    # Tests.
    live = [f for f in sources if f["status"] != "removed"]
    related = test_analyzer.related_tests(graph, [f["path"] for f in sources])
    failures = test_analyzer.relevant_failures(junit, related, changed_tests) if junit else []
    covered = _coverage(live, coverage)
    untested = [f["path"] for f in live if not any(f["path"] in s for s in related.values())]

    history = history_analyzer.summarize(
        change.history, [f.base_path for f in change.files], incidents or []
    )

    # Evidence records.
    refs: dict[str, list[str]] = {key: [] for key in WEIGHTS}
    for file in files:
        for symbol in file["symbols"]:
            identifier = evidence.add(
                "symbol",
                f"{symbol['kind'].capitalize()} {symbol['name']} was {symbol['change']} "
                f"(complexity {symbol['complexity']})",
                file["path"],
                lines=symbol["lines"],
            )
            refs["complexity"].append(identifier)
    dependent_refs = []
    for path, info in sorted(dependents.items(), key=lambda i: (i[1]["depth"], i[0])):
        uses = f", using {', '.join(info['uses'])}" if info["uses"] else ""
        dependent_refs.append(
            evidence.add(
                "dependency", f"{path} imports {info['via']}{uses}", path, depth=info["depth"]
            )
        )
    refs["dependency"] = dependent_refs
    for path, lines in covered["uncovered"].items():
        refs["testing"].append(
            evidence.add(
                "coverage_gap",
                f"{len(lines)} changed line(s) in {path} are not covered",
                path,
                lines=lines,
            )
        )
    for failure in failures:
        refs["testing"].append(
            evidence.add("test_failure", f"Test {failure['name']} failed", failure["test_file"])
        )
    untested_refs = [
        evidence.add("no_related_test", f"No test file imports {path}", path) for path in untested
    ]
    related_refs = [
        evidence.add("related_test", f"{path} is linked to {', '.join(covers)}", path)
        for path, covers in related.items()
    ]
    for path, info in history["files"].items():
        if info["fixes"]:
            subjects = "; ".join(c["subject"] for c in info["recent_fixes"])
            refs["history"].append(
                evidence.add("fix_history", f"{info['fixes']} earlier fix(es): {subjects}", path)
            )
        for incident in info["incidents"]:
            refs["history"].append(
                evidence.add("incident", f"Linked incident: {incident['title']}", path)
            )
    type_refs: dict[str, str] = {}
    for change_type in ("authentication", "payments", "database", "api", "configuration",
                        "dependencies"):  # fmt: skip
        matching = [f["path"] for f in files if change_type in f["types"]]
        if matching:
            type_refs[change_type] = evidence.add(
                "change_type",
                f"{change_type.capitalize()} files changed: {', '.join(matching[:5])}",
                matching[0],
                change_type=change_type,
            )
    refs["criticality"] = list(type_refs.values())

    values = {
        "complexity": features.complexity(sources, unsupported),
        "dependency": features.dependency(
            dependents,
            change.head_files is not None and change.snapshot_complete,
            untraceable,
            bool(sources),
            unsupported,
        ),
        "testing": features.testing(
            bool(sources) or bool(unsupported), untraceable, covered, failures
        ),
        "history": features.history(history, [f.base_path for f in change.files]),
        "criticality": features.criticality(files, critical_paths or []),
        "size": features.size(files),
    }
    result = score({key: value for key, (value, _) in values.items()})
    factors = [
        {
            "key": key,
            "name": FACTOR_NAMES[key],
            "weight": WEIGHTS[key],
            "value": value,
            "reason": reason,
            "evidence": refs.get(key, []),
        }
        for key, (value, reason) in values.items()
    ]

    missing = [f["reason"] for f in factors if f["value"] is None]
    if covered["unlisted_files"]:
        missing.append(
            f"The coverage report does not list {', '.join(covered['unlisted_files'][:5])}."
        )
    if sources and junit is None:
        missing.append("No test results were provided for this commit.")

    # Recommendations, each tied to the evidence that prompted it.
    recommendations: list[dict] = []

    def recommend(priority: str, text: str, ids: list[str]) -> None:
        recommendations.append({"priority": priority, "text": text, "evidence": ids[:10]})

    if failures:
        names = ", ".join(f["name"] for f in failures[:3])
        recommend("high", f"Fix the failing tests before merging: {names}.",
                  [e["id"] for e in evidence.items if e["kind"] == "test_failure"])  # fmt: skip
    for item in [e for e in evidence.items if e["kind"] == "coverage_gap"]:
        symbols = [
            s["name"] for f in sources if f["path"] == item["file"] for s in f["symbols"]
            if any(s["lines"][0] <= n <= s["lines"][1] for n in item["lines"])
        ]  # fmt: skip
        target = f"{', '.join(symbols[:3])} in {item['file']}" if symbols else item["file"]
        recommend("high", f"Add tests that exercise the uncovered lines of {target}.", [item["id"]])
    for file in sources:
        changed_api = [s["name"] for s in file["symbols"]
                       if s["signature_changed"] or s["change"] == "removed"]  # fmt: skip
        callers = [
            e["id"] for e in evidence.items
            if e["kind"] == "dependency" and dependents[e["file"]]["via"] == file["path"]
        ]  # fmt: skip
        if changed_api and callers:
            recommend("high", f"Check callers of {', '.join(changed_api[:3])}: its signature "
                      f"changed or it was removed in {file['path']}.", callers)  # fmt: skip
    if related:
        listed = " ".join(list(related)[:8])
        recommend("medium", f"Run the tests linked to this change: {listed}", related_refs)
    if untested_refs:
        recommend("medium", f"Add tests for {', '.join(untested[:5])}; no test imports them.",
                  untested_refs)  # fmt: skip
    advice = {
        "authentication": "Verify authorization and session regression scenarios.",
        "payments": "Verify payment flows, including failure and retry paths.",
        "database": "Check that the schema change works on existing data and can be rolled back.",
        "api": "Confirm that API consumers are compatible with the change.",
        "configuration": "Confirm the configuration values in every environment.",
        "dependencies": "Review the changelog of updated packages and run a dependency audit.",
    }
    for change_type, identifier in type_refs.items():
        recommend("medium", advice[change_type], [identifier])
    if sources and coverage is None:
        recommend("medium", "Upload a coverage report for the head commit so the testing gap "
                  "can be measured.", [])  # fmt: skip
    recommendations.sort(key=lambda r: PRIORITY[r["priority"]])

    # Release readiness is separate from the score: a failing test blocks a
    # release however small the change is.
    blockers = [f"Test {f['name']} failed" for f in failures]
    warnings = [r["text"] for r in recommendations if r["priority"] == "high" and not failures]
    if blockers:
        status = "not_ready"
    elif not result["determined"] or (sources and values["testing"][0] is None):
        status = "insufficient_evidence"
    elif warnings or result["category"] in ("High", "Critical"):
        status = "needs_review"
    else:
        status = "ready"

    top = [f for f in files if f["status"] != "removed"]
    nodes = [{"path": f["path"], "depth": 0, "is_test": is_test_file(f["path"])} for f in top]
    nodes += [
        {"path": p, "depth": i["depth"], "is_test": is_test_file(p), "uses": i["uses"]}
        for p, i in sorted(reached.items())
        # A changed test can also import changed code; list it once, as changed.
        if p not in {f["path"] for f in top}
    ]
    shown = {n["path"] for n in nodes}

    return {
        "engine_version": ENGINE_VERSION,
        "base_sha": change.base_sha,
        "head_sha": change.head_sha,
        "summary": {
            "files": len(files),
            "additions": sum(f["additions"] for f in files),
            "deletions": sum(f["deletions"] for f in files),
            "change_types": sorted({t for f in files for t in f["types"]}),
        },
        "changed_files": [{k: v for k, v in f.items() if k != "added_lines"} for f in files],
        "impact": {
            "nodes": nodes,
            "edges": sorted([a, b] for a, b in graph.edges if a in shown and b in shown),
            "dependents": len(dependents),
            "modules_total": len(parsed),
        },
        "tests": {
            "related": [{"path": p, "covers": s} for p, s in related.items()],
            "coverage": covered,
            "junit": None
            if junit is None
            else {
                "total": junit["total"],
                "failed": len(junit["failed"]),
                "skipped": junit["skipped"],
                "relevant_failures": failures,
            },
            "untested_files": untested,
        },
        "history": history,
        "evidence": evidence.items,
        "factors": factors,
        "score": result,
        "readiness": {"status": status, "blockers": blockers, "warnings": warnings},
        "recommendations": recommendations,
        "missing_evidence": missing,
        "limitations": change.limitations,
    }
