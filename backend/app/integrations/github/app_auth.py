"""GitHub App sign-in.

An organization may only use repositories that its admin could see on GitHub when
they linked the installation. The installation id in a callback is never trusted by
itself: it is checked against what the admin's own authorization can access.
"""

import time

import httpx2 as httpx
import jwt

from app.integrations.github.client import API, GitHubError

STATE_SECONDS = 600


class AppAuth:
    def __init__(
        self,
        app_id: str,
        slug: str,
        private_key: str,
        client_id: str,
        client_secret: str,
        transport: httpx.BaseTransport | None = None,
    ):
        self.app_id, self.slug, self.private_key = app_id, slug, private_key
        self.client_id, self.client_secret = client_id, client_secret
        self.transport = transport

    def install_url(self, organization_id: int, user_id: int) -> str:
        state = jwt.encode(
            {"org": organization_id, "sub": str(user_id), "exp": int(time.time()) + STATE_SECONDS},
            self.client_secret,
            algorithm="HS256",
        )
        return f"https://github.com/apps/{self.slug}/installations/new?state={state}"

    def read_state(self, state: str, user_id: int) -> int:
        """Return the organization id, if this user started the flow recently."""
        try:
            data = jwt.decode(state, self.client_secret, algorithms=["HS256"])
        except jwt.InvalidTokenError as error:
            raise GitHubError("The GitHub sign-in link is invalid or expired.", 400) from error
        if data.get("sub") != str(user_id):
            raise GitHubError("This GitHub sign-in was started by another user.", 403)
        return int(data["org"])

    def _call(self, method: str, url: str, token: str | None = None, **kwargs):
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "changeguard"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            with httpx.Client(timeout=30, transport=self.transport) as client:
                response = client.request(method, url, headers=headers, **kwargs)
        except httpx.HTTPError as error:
            raise GitHubError("Could not reach GitHub.") from error
        if not response.is_success:
            raise GitHubError(f"GitHub refused the app request ({response.status_code}).", 403)
        return response.json()

    def installation_token(self, installation_id: int, repository_id: int | None = None) -> str:
        now = int(time.time())
        app_token = jwt.encode(
            {"iat": now - 60, "exp": now + 540, "iss": self.app_id},
            self.private_key,
            algorithm="RS256",
        )
        body = {"repository_ids": [repository_id]} if repository_id else {}
        url = f"{API}/app/installations/{int(installation_id)}/access_tokens"
        return self._call("POST", url, app_token, json=body)["token"]

    def _pages(self, url: str, token: str, key: str):
        for page in range(1, 51):
            items = self._call("GET", url, token, params={"per_page": 100, "page": page})[key]
            yield from items
            if len(items) < 100:
                return

    def user_access(self, code: str, installation_id: int) -> tuple[str, list[int]]:
        """(account name, repository ids) the authorizing user can see in the installation."""
        answer = self._call(
            "POST",
            "https://github.com/login/oauth/access_token",
            json={"client_id": self.client_id, "client_secret": self.client_secret, "code": code},
        )
        token = answer.get("access_token")
        if not token:
            raise GitHubError("GitHub did not accept the sign-in code.", 400)
        for installation in self._pages(f"{API}/user/installations", token, "installations"):
            if installation["id"] == installation_id:
                url = f"{API}/user/installations/{installation_id}/repositories"
                ids = [r["id"] for r in self._pages(url, token, "repositories")]
                return installation["account"]["login"], ids
        raise GitHubError("Your GitHub account cannot access that installation.", 403)
