"""The HTTP workflow end to end, with SQLite and a fake GitHub."""

import hashlib
import hmac
import io
import json
import tarfile

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.deps import github_factory, session_factory
from app.api.v1.auth import login_limiter
from app.config import get_settings
from app.db.session import get_session
from app.demo.fixture import auth_coverage
from app.integrations.github.client import GitHubClient
from app.integrations.local_git import change_set_from_repo
from app.main import app
from app.models import Base

CSRF = {"x-changeguard-csrf": "1"}
PASSWORD = "test-only-password-1"
HEAD = "a" * 40
BASE = "b" * 40


def tarball(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, text in files.items():
            info = tarfile.TarInfo(f"acme-shop-x/{name}")
            info.size = len(text.encode())
            tar.addfile(info, io.BytesIO(text.encode()))
    return buffer.getvalue()


class FakeGitHub:
    """Serves one pull request built from the fixture's auth-change branch."""

    def __init__(self, shop):
        self.change = change_set_from_repo(shop, "main", "auth-change")
        self.private = False
        self.comments: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/repos/acme/shop")
        change = self.change
        if path == "":
            return httpx.Response(
                200, json={"id": 77, "full_name": "acme/shop", "private": self.private}
            )
        if path == "/pulls/5":
            return httpx.Response(200, json={
                "title": change.title, "head": {"sha": HEAD}, "base": {"sha": BASE},
                "state": "open", "user": {"login": "dev"}, "body": "",
            })  # fmt: skip
        if path == f"/compare/{BASE}...{HEAD}":
            return httpx.Response(200, json={"merge_base_commit": {"sha": BASE}})
        if path == "/pulls/5/files":
            return httpx.Response(200, json=[
                {"filename": f.path, "status": f.status, "additions": f.additions,
                 "deletions": f.deletions, "patch": f.patch}
                for f in change.files
            ])  # fmt: skip
        if path == f"/tarball/{HEAD}":
            return httpx.Response(200, content=tarball(change.head_files))
        if path == f"/tarball/{BASE}":
            return httpx.Response(200, content=tarball(change.base_files))
        if path == "/commits":
            commits = change.history.get(request.url.params["path"], [])
            return httpx.Response(
                200, json=[{"sha": c.sha, "commit": {"message": c.message}} for c in commits]
            )
        if path == "/issues/5/comments" and request.method == "POST":
            self.comments.append(json.loads(request.content)["body"])
            return httpx.Response(201, json={"html_url": "https://example.test/comment"})
        return httpx.Response(404, json={})


@pytest.fixture
def github(shop):
    return FakeGitHub(shop)


@pytest.fixture
def make_client(github):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)

    def sessions():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = sessions
    app.dependency_overrides[session_factory] = lambda: lambda: Session(engine)
    app.dependency_overrides[github_factory] = lambda: (
        lambda *installation: GitHubClient("test-token", transport=httpx.MockTransport(github))
    )
    login_limiter.attempts.clear()
    yield lambda: TestClient(app, headers=CSRF)
    app.dependency_overrides.clear()


def register(client, email, organization):
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "organization_name": organization},
    )
    assert response.status_code == 201, response.text
    return response.json()["organizations"][0]["id"]


@pytest.fixture
def owner(make_client):
    client = make_client()
    client.org = register(client, "owner@example.com", "Acme")
    response = client.post(
        "/api/v1/repositories/connect",
        json={"organization_id": client.org, "full_name": "acme/shop"},
    )
    assert response.status_code == 201, response.text
    client.repo = response.json()["id"]
    return client


def analyze(client):
    response = client.post(f"/api/v1/repositories/{client.repo}/pull-requests", json={"number": 5})
    assert response.status_code == 202, response.text
    return client.get(f"/api/v1/analyses/{response.json()['id']}").json()


def upload(client, content, kind="coverage", sha=HEAD):
    return client.post(
        f"/api/v1/repositories/{client.repo}/evidence",
        data={"kind": kind, "commit_sha": sha},
        files={"file": ("report.xml", content)},
    )


def test_full_workflow(owner, github):
    first = analyze(owner)
    assert first["status"] == "completed", first["error"]
    assert first["readiness"] == "insufficient_evidence"

    assert upload(owner, auth_coverage()).status_code == 201
    second = analyze(owner)
    assert second["readiness"] == "needs_review" and second["determined"]
    assert second["report"]["tests"]["coverage"]["uncovered"]
    # The earlier snapshot is unchanged.
    assert owner.get(f"/api/v1/analyses/{first['id']}").json()["report"] == first["report"]

    for part in ("risk-factors", "dependencies", "recommendations"):
        assert owner.get(f"/api/v1/analyses/{second['id']}/{part}").status_code == 200
    overview = owner.get("/api/v1/analytics/overview", params={"organization_id": owner.org})
    assert overview.json()["analyzed_pull_requests"] == 1

    url = f"/api/v1/analyses/{second['id']}"
    assert owner.post(f"{url}/outcome", json={"outcome": "regression"}).status_code == 200
    assert owner.post(f"{url}/comment", json={}).status_code == 422
    assert github.comments == []  # nothing is posted without confirmation
    assert owner.post(f"{url}/comment", json={"confirm": True}).status_code == 201
    assert "ChangeGuard assessment" in github.comments[0]

    actions = [
        log["action"]
        for log in owner.get("/api/v1/audit-logs", params={"organization_id": owner.org}).json()
    ]
    assert {"repository.connected", "analysis.started", "comment.posted"} <= set(actions)


def test_evidence_for_another_commit_is_ignored(owner):
    upload(owner, auth_coverage(), sha="c" * 40)
    assert analyze(owner)["report"]["tests"]["coverage"]["available"] is False


def test_bad_upload_is_rejected(owner):
    assert upload(owner, b"nonsense").status_code == 422
    assert upload(owner, auth_coverage(), sha="not-a-sha").status_code == 422


def test_tenants_cannot_see_each_other(owner, make_client):
    analysis = analyze(owner)
    other = make_client()
    other_org = register(other, "intruder@example.com", "Other")
    for url in (
        f"/api/v1/analyses/{analysis['id']}",
        f"/api/v1/pull-requests/{analysis['pull_request']['id']}",
        f"/api/v1/repositories/{owner.repo}",
        f"/api/v1/repositories?organization_id={owner.org}",
        f"/api/v1/analytics/overview?organization_id={owner.org}",
        f"/api/v1/audit-logs?organization_id={owner.org}",
        f"/api/v1/organizations/{owner.org}/members",
    ):
        assert other.get(url).status_code == 404, url
    assert upload_as(other, owner.repo).status_code == 404
    mine = other.get("/api/v1/repositories", params={"organization_id": other_org})
    assert mine.json() == []


def upload_as(client, repository_id):
    client.repo = repository_id
    return upload(client, auth_coverage())


def test_viewer_can_read_but_not_act(owner, make_client):
    viewer = make_client()
    register(viewer, "viewer@example.com", "Own")
    owner.post(
        f"/api/v1/organizations/{owner.org}/members",
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    assert viewer.get(f"/api/v1/repositories/{owner.repo}").status_code == 200
    response = viewer.post(f"/api/v1/repositories/{owner.repo}/pull-requests", json={"number": 5})
    assert response.status_code == 403


def test_last_owner_cannot_be_demoted(owner):
    response = owner.post(
        f"/api/v1/organizations/{owner.org}/members",
        json={"email": "owner@example.com", "role": "viewer"},
    )
    assert response.status_code == 409


def test_authentication(make_client):
    client = make_client()
    assert client.get("/api/v1/auth/me").status_code == 401
    register(client, "a@example.com", "A")
    assert client.get("/api/v1/auth/me").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
    wrong = {"email": "a@example.com", "password": "wrong-password"}
    codes = [client.post("/api/v1/auth/login", json=wrong).status_code for _ in range(11)]
    assert codes == [401] * 10 + [429]


def test_state_changes_need_the_csrf_header(make_client):
    client = TestClient(app)
    assert client.post("/api/v1/auth/logout").status_code == 403


def test_private_repository_is_refused_by_default(owner, github):
    github.private = True
    result = analyze(owner)
    assert result["status"] == "failed" and "Private repositories" in result["error"]


def test_webhook(owner, monkeypatch):
    body = json.dumps({"action": "opened", "number": 5, "repository": {"id": 77}}).encode()

    def send(signature):
        return owner.post(
            "/api/v1/webhooks/github",
            content=body,
            headers={"x-github-event": "pull_request", "x-hub-signature-256": signature},
        )

    assert send("sha256=0").status_code == 503  # no secret configured
    monkeypatch.setattr(get_settings(), "github_webhook_secret", "test-secret")
    assert send("sha256=0").status_code == 401
    good = "sha256=" + hmac.new(b"test-secret", body, hashlib.sha256).hexdigest()
    assert send(good).json() == {"queued": 1}


def test_repository_deletion_needs_confirmation(owner):
    url = f"/api/v1/repositories/{owner.repo}"
    assert owner.delete(url, params={"confirm": "wrong"}).status_code == 422
    assert owner.delete(url, params={"confirm": "acme/shop"}).status_code == 204


def test_bodies_without_a_declared_length_are_refused(make_client):
    chunks = iter([b"{}"])
    response = make_client().post("/api/v1/auth/login", content=chunks, headers=CSRF)
    assert response.status_code == 411


def test_removing_a_member(owner, make_client):
    other = make_client()
    register(other, "helper@example.com", "Helper Co")
    members = f"/api/v1/organizations/{owner.org}/members"
    added = owner.post(members, json={"email": "helper@example.com", "role": "member"})
    assert added.status_code == 201, added.text
    removed = owner.delete(f"{members}/{added.json()['user_id']}")
    assert removed.status_code == 204, removed.text
    assert [m["email"] for m in owner.get(members).json()] == ["owner@example.com"]
    log = owner.get(f"/api/v1/audit-logs?organization_id={owner.org}").json()
    assert log[0]["action"] == "member.removed"
    assert log[0]["detail"] == {"member": "helper@example.com"}
