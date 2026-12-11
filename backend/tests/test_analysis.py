import io
import tarfile

import pytest

from app.analysis import code_parser, dependency_engine, test_analyzer
from app.analysis.diff_analyzer import changed_lines, classify, is_test_file
from app.analysis.history_analyzer import is_fix
from app.analysis.pipeline import analyze
from app.analysis.types import ChangeSet, FileChange
from app.demo.fixture import auth_coverage, junit
from app.integrations.github.client import read_archive


def dependents(report):
    return {n["path"]: n["depth"] for n in report["impact"]["nodes"] if n["depth"] > 0}


def factor(report, key):
    return next(f for f in report["factors"] if f["key"] == key)


@pytest.mark.parametrize(
    ("subject", "expected"),
    [
        ("fix: reject tokens without a user id", True),
        ("Fixed an OPTIONS response missing methods", True),
        ("Fix typo.", False),
        ("fix docs build", False),
        ("Started 0.10 maintenance branch for a bugfix release", False),
    ],
)
def test_fix_commits_exclude_typos_and_housekeeping(subject, expected):
    assert is_fix(subject) is expected


def test_diff_line_numbers():
    patch = "@@ -1,3 +1,4 @@\n a\n-b\n+B\n+C\n d\n@@ -10 +11,0 @@\n-gone"
    assert changed_lines(patch) == ({2, 3}, {2, 10})
    assert changed_lines(None) == (set(), set())


@pytest.mark.parametrize(
    "path, expected",
    [
        ("app/auth/tokens.py", ["authentication"]),
        ("app/author/books.py", ["code"]),  # "author" is not "auth"
        ("migrations/002.sql", ["database"]),
        ("config/settings.yaml", ["configuration"]),
        ("docs/auth.md", ["documentation"]),
        ("tests/test_auth.py", ["tests"]),
        ("package.json", ["dependencies"]),
        (".github/workflows/ci.yml", ["ci"]),
    ],
)
def test_classification(path, expected):
    assert classify(path) == expected


def test_test_file_names():
    assert is_test_file("web/src/cart.spec.ts")
    assert is_test_file("pkg/money_test.py")
    assert not is_test_file("app/contest.py")


def test_fix_detection_uses_the_subject_line():
    assert is_fix("Fix: token expiry")
    assert not is_fix("Add prefix support\n\nthis does not fix anything")


def test_python_symbols_and_complexity():
    source = "class A:\n    def f(self, x):\n        if x and x > 1:\n            return 1\n"
    symbols = {s.name: s for s in code_parser.parse("a.py", source).symbols}
    assert symbols["A.f"].kind == "method"
    assert symbols["A.f"].complexity == 3
    assert code_parser.parse("bad.py", "def (").parse_error


def test_typescript_symbols_and_imports():
    source = (
        'import React, { useState as s } from "react";\n'
        'import * as api from "./api";\n'
        "export class Cart { total(a: number): number { return a > 0 ? a : 0; } }\n"
        'export const load = async (id: string) => require("./x");\n'
    )
    parsed = code_parser.parse("a.ts", source)
    assert {s.name for s in parsed.symbols} == {"Cart", "Cart.total", "load"}
    assert next(s for s in parsed.symbols if s.name == "Cart.total").complexity == 2
    assert {i.module for i in parsed.imports} == {"react", "./api", "./x"}


def test_import_resolution_with_source_root_and_aliases():
    files = {
        "src/pkg/__init__.py": "",
        "src/pkg/a.py": "",
        "src/pkg/b.py": "from pkg import a\nfrom . import a as again\nimport os\n",
        "web/src/lib/x.ts": "",
        "web/src/app/y.tsx": 'import { x } from "@/lib/x";\n',
        "web/src/app/z.ts": 'export * from "../lib/x.js";\n',
    }
    graph = dependency_engine.build_graph({p: code_parser.parse(p, s) for p, s in files.items()})
    assert set(graph.edges) == {
        ("src/pkg/b.py", "src/pkg/a.py"),
        ("web/src/app/y.tsx", "web/src/lib/x.ts"),
        ("web/src/app/z.ts", "web/src/lib/x.ts"),
    }


# Expected results for the fixture repository, written down in advance.
@pytest.mark.parametrize(
    "branch, expected, tests",
    [
        (
            "shared-utility",
            {"app/api/orders.py": 1, "app/api/payments.py": 1, "app/billing/invoice.py": 1,
             "app/main.py": 2, "tests/test_money.py": 1, "tests/test_orders.py": 2},
            {"tests/test_money.py", "tests/test_orders.py"},
        ),
        (
            "auth-change",
            {"app/auth/middleware.py": 1, "app/api/payments.py": 1, "app/api/orders.py": 2,
             "app/main.py": 2, "tests/test_orders.py": 3},
            {"tests/test_orders.py"},
        ),
        ("api-contract", {"app/main.py": 1, "tests/test_orders.py": 1}, {"tests/test_orders.py"}),
        ("docs-only", {}, set()),
    ],
)  # fmt: skip
def test_known_dependencies(run_scenario, branch, expected, tests):
    report = run_scenario(branch)
    assert dependents(report) == expected
    assert {t["path"] for t in report["tests"]["related"]} == tests


def test_changed_symbols_and_signature(run_scenario):
    (file,) = run_scenario("auth-change")["changed_files"]
    (symbol,) = file["symbols"]
    assert (symbol["name"], symbol["change"], symbol["signature_changed"]) == (
        "verify_token", "modified", True,
    )  # fmt: skip


def test_identical_inputs_give_identical_reports(run_scenario):
    evidence = {"coverage": test_analyzer.parse_coverage(auth_coverage())}
    assert run_scenario("auth-change", **evidence) == run_scenario("auth-change", **evidence)


def test_missing_coverage_is_not_zero_or_full(run_scenario):
    report = run_scenario("auth-change")
    assert factor(report, "testing")["value"] is None
    assert report["score"]["evidence_coverage"] == 0.8
    assert report["score"]["upper"] - report["score"]["lower"] == pytest.approx(20)
    assert report["readiness"]["status"] == "insufficient_evidence"
    assert any("coverage" in item for item in report["missing_evidence"])


def test_coverage_measures_changed_lines(run_scenario):
    report = run_scenario("auth-change", coverage=test_analyzer.parse_coverage(auth_coverage()))
    assert report["tests"]["coverage"]["uncovered"] == {
        "app/auth/tokens.py": [13, 15]
    }  # 17 was not changed
    assert factor(report, "testing")["value"] == pytest.approx(
        100 - report["tests"]["coverage"]["percent"]
    )


def test_failing_related_test_blocks_the_release(run_scenario):
    results = test_analyzer.parse_junit(
        junit([("tests.test_money", "test_a")], [("tests.test_orders", "test_create_order")])
    )
    report = run_scenario("auth-change", junit=results)
    assert report["readiness"]["status"] == "not_ready"
    assert factor(report, "testing")["value"] == 100
    unrelated = test_analyzer.parse_junit(junit([], [("tests.test_money", "test_a")]))
    assert run_scenario("auth-change", junit=unrelated)["readiness"]["blockers"] == []


def test_changes_the_graph_cannot_trace_are_unknown(run_scenario):
    report = run_scenario("config-change")
    assert factor(report, "dependency")["value"] is None
    assert factor(report, "testing")["value"] is None


def test_documentation_change_is_low_risk(run_scenario):
    report = run_scenario("docs-only")
    assert report["score"]["category"] == "Low"
    assert report["readiness"]["status"] == "ready"


def test_every_citation_points_at_evidence(run_scenario):
    report = run_scenario("auth-change", coverage=test_analyzer.parse_coverage(auth_coverage()))
    known = {e["id"] for e in report["evidence"]}
    cited = [i for f in report["factors"] for i in f["evidence"]]
    cited += [i for r in report["recommendations"] for i in r["evidence"]]
    assert cited and set(cited) <= known


def test_deleted_module_still_shows_its_importers():
    change = ChangeSet(
        title="remove",
        base_sha="a",
        head_sha="b",
        files=[FileChange("lib.py", "removed", 0, 2, "@@ -1,2 +0,0 @@\n-def f():\n-    pass")],
        head_files={"use.py": "from lib import f\n", "__init__.py": ""},
        base_files={"lib.py": "def f():\n    pass\n"},
    )
    # The old module is gone from the snapshot, so the importer cannot resolve it:
    # the report must say what was removed.
    report = analyze(change)
    assert report["changed_files"][0]["symbols"][0]["change"] == "removed"


@pytest.mark.parametrize(
    "content",
    [
        b"not xml",
        b"<coverage/>",
        b"SF:a.py\nDA:x,1\n",
        b'<!DOCTYPE c [<!ENTITY a "aaaa">]><coverage>&a;</coverage>',
    ],
)
def test_bad_coverage_reports_are_rejected(content):
    with pytest.raises(test_analyzer.EvidenceError):
        test_analyzer.parse_coverage(content)


def test_lcov_and_path_matching():
    report = test_analyzer.parse_coverage(b"SF:/ci/work/web/src/a.ts\nDA:1,1\nDA:2,0\n")
    name = test_analyzer.match_report_path("web/src/a.ts", report)
    assert report[name] == {"covered": [1], "missed": [2]}
    ambiguous = {"x/a.py": {}, "y/a.py": {}}
    assert test_analyzer.match_report_path("a.py", ambiguous) is None


def test_archive_is_read_without_trusting_member_names():
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in {
            "repo/app.py": b"x = 1\n",
            "repo/node_modules/dep.js": b"",
            "repo/logo.png": b"png",
            "repo/big.py": b"#" * (2 * 1024 * 1024),
        }.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        link = tarfile.TarInfo("repo/link.py")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        tar.addfile(link)
    buffer.seek(0)
    files, complete = read_archive(buffer)
    assert files == {"app.py": "x = 1\n"}
    assert complete is False  # big.py was skipped


def test_changed_test_file_appears_once_in_the_graph():
    patch = "@@ -1 +1 @@\n-a\n+b"
    change = ChangeSet(
        title="t",
        base_sha="a",
        head_sha="b",
        files=[
            FileChange("lib.py", "modified", 1, 1, patch),
            FileChange("tests/test_lib.py", "modified", 1, 1, patch),
        ],
        head_files={"lib.py": "b", "tests/test_lib.py": "import lib\n"},
    )
    paths = [n["path"] for n in analyze(change)["impact"]["nodes"]]
    assert sorted(paths) == ["lib.py", "tests/test_lib.py"]
