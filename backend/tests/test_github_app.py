"""GitHub App linking: an organization gets only what its admin can see."""

from urllib.parse import parse_qs, urlparse

import httpx2 as httpx
import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.api.deps import app_auth
from app.integrations.github.app_auth import AppAuth
from app.main import app
from tests import test_api

SECRET = "test-only-client-secret-0123456789abcdef"
VISIBLE = [77]  # repository ids the authorizing user can see
github, make_client, register = test_api.github, test_api.make_client, test_api.register


def fake_github(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/login/oauth/access_token":
        return httpx.Response(200, json={"access_token": "user-token"})
    if path == "/user/installations":
        return httpx.Response(
            200, json={"installations": [{"id": 9, "account": {"login": "acme"}}]}
        )
    if path == "/user/installations/9/repositories":
        return httpx.Response(200, json={"repositories": [{"id": i} for i in VISIBLE]})
    if path == "/app/installations/9/access_tokens":
        return httpx.Response(201, json={"token": "installation-token"})
    return httpx.Response(404, json={})


@pytest.fixture(scope="module")
def private_key():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


@pytest.fixture
def auth(private_key):
    return AppAuth(
        "1", "changeguard-test", private_key, "client", SECRET, httpx.MockTransport(fake_github)
    )


@pytest.fixture
def admin(make_client, auth):
    app.dependency_overrides[app_auth] = lambda: auth
    client = make_client()
    client.org = register(client, "owner@example.com", "Acme")
    return client


def state_for(client):
    url = client.get(f"/api/v1/github/install?organization_id={client.org}").json()["url"]
    return parse_qs(urlparse(url).query)["state"][0]


def callback(client, state, installation=9):
    return client.get(
        "/api/v1/github/callback",
        params={"code": "c", "installation_id": installation, "state": state},
        follow_redirects=False,
    )


def test_linking_records_what_the_admin_can_see(admin):
    response = callback(admin, state_for(admin))
    assert response.status_code == 303, response.text
    status = admin.get(f"/api/v1/github/status?organization_id={admin.org}").json()
    assert status["installations"] == [{"account": "acme", "repositories": 1}]


def test_someone_elses_installation_is_refused(admin):
    assert callback(admin, state_for(admin), installation=1234).status_code == 403


def test_a_link_started_by_another_user_is_refused(admin, make_client):
    other = make_client()
    other.org = register(other, "other@example.com", "Other")
    assert callback(admin, state_for(other)).status_code == 403
    assert callback(admin, "not-a-state").status_code == 400


def test_a_forged_state_for_another_organization_is_refused(admin):
    forged = jwt.encode({"org": 999, "sub": "1", "exp": 9999999999}, "x" * 40, "HS256")
    assert callback(admin, forged).status_code == 400


def test_private_repository_needs_a_grant(admin, github):
    github.private = True
    body = {"organization_id": admin.org, "full_name": "acme/shop"}
    assert admin.post("/api/v1/repositories/connect", json=body).status_code == 403
    callback(admin, state_for(admin))
    response = admin.post("/api/v1/repositories/connect", json=body)
    assert response.status_code == 201, response.text
