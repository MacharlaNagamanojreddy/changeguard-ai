"""A small shop repository with known dependencies and one branch per scenario.

Used by the tests and by the demo seed. Every relationship is intentional, so
expected results can be written down exactly.
"""

import subprocess
from pathlib import Path

BASE_FILES = {
    "app/__init__.py": "",
    "app/utils/__init__.py": "",
    "app/utils/money.py": """def round_cents(amount):
    return round(amount, 2)


def format_amount(amount, currency="INR"):
    return f"{currency} {round_cents(amount):.2f}"
""",
    "app/auth/__init__.py": "",
    "app/auth/tokens.py": """import hashlib


def issue_token(user_id, secret):
    return f"{user_id}:{hashlib.sha256(secret.encode()).hexdigest()}"


def verify_token(token, secret):
    user_id, _, digest = token.partition(":")
    if digest != hashlib.sha256(secret.encode()).hexdigest():
        return None
    return user_id
""",
    "app/auth/middleware.py": """from app.auth.tokens import verify_token


def require_user(headers, secret):
    user = verify_token(headers.get("authorization", ""), secret)
    if user is None:
        raise PermissionError("unauthorized")
    return user
""",
    "app/api/__init__.py": "",
    "app/api/orders.py": """from app.auth.middleware import require_user
from app.utils.money import format_amount


def create_order(headers, items, secret):
    user = require_user(headers, secret)
    total = sum(item["price"] for item in items)
    return {"user": user, "total": format_amount(total)}
""",
    "app/api/payments.py": """from app.auth.tokens import verify_token
from app.utils.money import round_cents


def charge(token, amount, secret):
    if verify_token(token, secret) is None:
        raise PermissionError("unauthorized")
    return round_cents(amount)
""",
    "app/billing/__init__.py": "",
    "app/billing/invoice.py": """from ..utils import money


def invoice_total(lines):
    return money.round_cents(sum(lines))
""",
    "app/main.py": "from app.api import orders, payments\n",
    "tests/test_money.py": """from app.utils.money import format_amount


def test_format_amount():
    assert format_amount(1) == "INR 1.00"
""",
    "tests/test_orders.py": """from app.api.orders import create_order


def test_create_order():
    assert create_order
""",
    "web/src/api.ts": """export async function getCart(id: string) {
  return fetch(`/cart/${id}`);
}
""",
    "web/src/cart.ts": """import { getCart } from "./api";

export const loadCart = async (id: string) => getCart(id);
""",
    "config/settings.yaml": "currency: INR\ntoken_ttl_minutes: 60\n",
    "migrations/001_init.sql": "CREATE TABLE orders (id serial PRIMARY KEY);\n",
    "README.md": "# Shop\n",
}

HISTORY = [
    (
        "fix: reject tokens without a user id",
        "app/auth/tokens.py",
        "    return user_id\n",
        "    return user_id or None\n",
    ),
    (
        "fix bug: compare token digest in constant time",
        "app/auth/tokens.py",
        "    if digest != hashlib.sha256(secret.encode()).hexdigest():\n",
        "    if not hmac.compare_digest(digest, hashlib.sha256(secret.encode()).hexdigest()):\n",
    ),
]

NEW_VERIFY = """def verify_token(token, secret, allow_service=False):
    user_id, _, digest = token.partition(":")
    expected = hashlib.sha256(secret.encode()).hexdigest()
    if allow_service and user_id.startswith("svc-"):
        return user_id
    if not digest or not hmac.compare_digest(digest, expected):
        return None
    if user_id == "admin" or user_id == "root":
        return None
    return user_id or None
"""

# scenario -> (title, {path: new content, or a function of the old content})
SCENARIOS = {
    "auth-change": (
        "Allow service accounts in token verification",
        {"app/auth/tokens.py": lambda old: old[: old.index("def verify_token")] + NEW_VERIFY},
    ),
    "shared-utility": (
        "Round amounts half-up",
        {
            "app/utils/money.py": lambda old: old.replace(
                "    return round(amount, 2)\n", "    return int(amount * 100 + 0.5) / 100\n"
            )
        },
    ),
    "api-contract": (
        "Add coupon to order creation",
        {
            "app/api/orders.py": lambda old: old.replace(
                "def create_order(headers, items, secret):",
                "def create_order(headers, items, secret, coupon=None):",
            ).replace(
                '    total = sum(item["price"] for item in items)\n',
                '    total = sum(item["price"] for item in items)\n'
                '    if coupon == "HALF":\n        total = total / 2\n',
            )
        },
    ),
    "schema-change": (
        "Add status column to orders",
        {"migrations/002_status.sql": "ALTER TABLE orders ADD COLUMN status text NOT NULL;\n"},
    ),
    "config-change": (
        "Extend token lifetime",
        {"config/settings.yaml": "currency: INR\ntoken_ttl_minutes: 43200\n"},
    ),
    "docs-only": ("Document the shop", {"README.md": "# Shop\n\nA demo service.\n"}),
}


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Demo", "-c", "user.email=demo@example.com",
         "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
        check=True, capture_output=True,
    )  # fmt: skip


def _write(repo: Path, path: str, content: str) -> None:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


def build_fixture(repo: Path) -> None:
    """Create the repository in an empty directory, with a branch per scenario."""
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", "-b", "main")
    for path, content in BASE_FILES.items():
        _write(repo, path, content)
    _commit(repo, "Initial shop service")
    for message, path, old, new in HISTORY:
        text = (repo / path).read_text().replace(old, new)
        if "hmac." in new:
            text = text.replace("import hashlib\n", "import hashlib\nimport hmac\n")
        _write(repo, path, text)
        _commit(repo, message)
    for branch, (title, changes) in SCENARIOS.items():
        _git(repo, "checkout", "-q", "-b", branch, "main")
        for path, change in changes.items():
            old = (repo / path).read_text() if (repo / path).exists() else ""
            _write(repo, path, change(old) if callable(change) else change)
        _commit(repo, title)
    _git(repo, "checkout", "-q", "main")


def cobertura(files: dict[str, tuple[list[int], list[int]]]) -> bytes:
    """Coverage XML from {path: (covered lines, missed lines)}."""
    classes = "".join(
        f'<class filename="{path}"><lines>'
        + "".join(f'<line number="{n}" hits="1"/>' for n in covered)
        + "".join(f'<line number="{n}" hits="0"/>' for n in missed)
        + "</lines></class>"
        for path, (covered, missed) in files.items()
    )
    return f"<coverage><packages><package><classes>{classes}</classes></package></packages></coverage>".encode()


def junit(passed: list[tuple[str, str]], failed: list[tuple[str, str]] = ()) -> bytes:
    """JUnit XML from (classname, name) pairs."""
    cases = "".join(f'<testcase classname="{c}" name="{n}"/>' for c, n in passed)
    cases += "".join(
        f'<testcase classname="{c}" name="{n}"><failure message="failed"/></testcase>'
        for c, n in failed
    )
    return f"<testsuite>{cases}</testsuite>".encode()


# Executable lines of the changed verify_token; the early-return paths are untested.
def auth_coverage() -> bytes:
    return cobertura(
        {"app/auth/tokens.py": ([1, 2, 5, 6, 9, 10, 11, 12, 14, 16, 18], [13, 15, 17])}
    )
