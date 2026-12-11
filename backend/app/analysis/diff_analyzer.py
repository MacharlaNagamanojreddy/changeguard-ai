"""Unified diff line numbers and change-type classification."""

import re
from pathlib import PurePosixPath

HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def changed_lines(patch: str | None) -> tuple[set[int], set[int]]:
    """Return (line numbers added in head, line numbers removed from base)."""
    added: set[int] = set()
    removed: set[int] = set()
    old = new = None
    for line in (patch or "").split("\n"):
        header = HUNK.match(line)
        if header:
            old, new = int(header[1]), int(header[2])
            continue
        if old is None or line.startswith("\\"):
            continue
        if line.startswith("+"):
            added.add(new)
            new += 1
        elif line.startswith("-"):
            removed.add(old)
            old += 1
        else:
            old += 1
            new += 1
    return added, removed


SOURCE_SUFFIXES = {".py", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}
# Source code in languages the parser does not handle yet.
UNSUPPORTED_SOURCE = {
    ".java", ".cs", ".go", ".rb", ".rs", ".php", ".c", ".cc", ".cpp", ".h", ".hpp",
    ".swift", ".kt", ".scala", ".vue", ".svelte", ".sh",
}  # fmt: skip
DOC_SUFFIXES = {".md", ".rst", ".txt", ".adoc"}
CONFIG_SUFFIXES = {".yaml", ".yml", ".toml", ".ini", ".cfg", ".env", ".json", ".properties"}
DEPENDENCY_FILES = {
    "requirements.txt", "pyproject.toml", "package.json", "package-lock.json", "poetry.lock",
    "uv.lock", "yarn.lock", "pnpm-lock.yaml", "pipfile", "pipfile.lock", "go.mod", "pom.xml",
}  # fmt: skip

WORDS = {
    "authentication": {"auth", "authn", "authz", "authentication", "authorization", "login",
                       "session", "sessions", "token", "tokens", "password", "passwords",
                       "permission", "permissions", "security", "oauth", "jwt"},
    "payments": {"payment", "payments", "billing", "checkout", "invoice", "invoices", "charge"},
    "database": {"migration", "migrations", "schema", "schemas", "models", "model", "db",
                 "database", "alembic"},
    "api": {"api", "routes", "router", "routers", "controllers", "endpoints", "handlers", "views"},
}  # fmt: skip


def is_test_file(path: str) -> bool:
    p = PurePosixPath(path)
    if p.suffix not in SOURCE_SUFFIXES:
        return False
    name = p.name
    if name.startswith("test_") or p.stem.endswith("_test") or name == "conftest.py":
        return True
    if ".test." in name or ".spec." in name:
        return True
    return any(part in {"tests", "test", "__tests__", "e2e"} for part in p.parts[:-1])


def is_runnable_test(path: str) -> bool:
    """A test file to run, as opposed to fixtures and helpers inside a test folder."""
    p = PurePosixPath(path)
    return is_test_file(path) and (
        p.name.startswith("test_")
        or p.stem.endswith("_test")
        or ".test." in p.name
        or ".spec." in p.name
        or "__tests__" in p.parts[:-1]
    )


def classify(path: str) -> list[str]:
    """Change types for one file. Documentation and tests are exclusive types."""
    p = PurePosixPath(path)
    name = p.name.lower()
    if name in DEPENDENCY_FILES or name.startswith("requirements"):
        return ["dependencies"]
    if p.suffix in DOC_SUFFIXES or "docs" in p.parts[:-1]:
        return ["documentation"]
    if is_test_file(path):
        return ["tests"]
    if path.startswith((".github/", ".gitlab", ".circleci/")):
        return ["ci"]
    types = []
    words = set()
    for part in [*p.parts[:-1], p.stem]:
        words.update(re.split(r"[_\-.]", part.lower()))
    for change_type, vocabulary in WORDS.items():
        if words & vocabulary:
            types.append(change_type)
    if p.suffix == ".sql" and "database" not in types:
        types.append("database")
    if p.suffix in CONFIG_SUFFIXES or name.startswith(("dockerfile", ".env")) or "config" in words:
        types.append("configuration")
    return types or ["code"]
