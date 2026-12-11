"""Fill a development database with a demo account and analyzed pull requests.

    python -m app.demo.seed

The reports come from the real engine, run on the fixture repository. The pull
requests, the incident and the CI results are invented for the demonstration.
The credentials below are for local development only.
"""

import sys
import tempfile
from datetime import date
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import test_analyzer
from app.config import get_settings
from app.core.security import hash_password
from app.db.session import get_engine
from app.demo.fixture import SCENARIOS, auth_coverage, build_fixture, cobertura, junit
from app.integrations.local_git import change_set_from_repo
from app.models import (
    Analysis,
    EvidenceUpload,
    Incident,
    Membership,
    Organization,
    PullRequest,
    Repository,
    User,
)
from app.services.analysis_service import store_report

DEMO_EMAIL = "demo@changeguard.local"
DEMO_PASSWORD = "demo-password-local-only"


def seed(session: Session, workdir: Path) -> bool:
    """Create the demo organization. Returns False if it already exists."""
    if session.scalar(select(User).where(User.email == DEMO_EMAIL)):
        return False
    build_fixture(workdir)
    user = User(email=DEMO_EMAIL, password_hash=hash_password(DEMO_PASSWORD))
    organization = Organization(name="Demo Organization")
    session.add_all([user, organization])
    session.flush()
    session.add(Membership(organization_id=organization.id, user_id=user.id, role="owner"))
    repository = Repository(
        organization_id=organization.id, full_name="demo/shop", critical_paths=[]
    )
    session.add(repository)
    session.flush()
    session.add(
        Incident(
            repository_id=repository.id,
            title="Expired tokens were accepted",
            occurred_on=date(2026, 9, 14),
            files=["app/auth/tokens.py"],
        )
    )

    evidence = {
        "auth-change": [
            ("coverage", test_analyzer.parse_coverage(auth_coverage())),
            ("junit", test_analyzer.parse_junit(junit([("tests.test_orders", "test_create_order")]))),
        ],
        "shared-utility": [
            ("coverage", test_analyzer.parse_coverage(cobertura({"app/utils/money.py": ([2], [])}))),
            ("junit", test_analyzer.parse_junit(junit([], [("tests.test_money", "test_format_amount")]))),
        ],
        "docs-only": [],
    }  # fmt: skip
    for number, branch in enumerate(SCENARIOS, start=1):
        change = change_set_from_repo(workdir, "main", branch)
        change.number = number
        for kind, data in evidence.get(branch, []):
            session.add(
                EvidenceUpload(
                    repository_id=repository.id, commit_sha=change.head_sha, kind=kind, data=data
                )
            )
        pull = PullRequest(repository_id=repository.id, number=number, title=change.title)
        session.add(pull)
        session.flush()
        analysis = Analysis(pull_request_id=pull.id, status="running")
        session.add(analysis)
        session.flush()
        store_report(session, analysis, change)
    session.commit()
    return True


def main() -> int:
    if get_settings().app_env != "development":
        print("Demo data is only created when APP_ENV=development.", file=sys.stderr)
        return 1
    with Session(get_engine()) as session, tempfile.TemporaryDirectory() as workdir:
        created = seed(session, Path(workdir) / "shop")
    print("Demo data created." if created else "Demo data already exists.")
    print(f"Sign-in details are in {__file__}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
