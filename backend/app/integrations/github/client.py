"""Read-mostly GitHub REST client. Repository content is read in memory only."""

import io
import re
import tarfile
from pathlib import PurePosixPath

import httpx2 as httpx

from app.analysis.diff_analyzer import SOURCE_SUFFIXES
from app.analysis.types import ChangeSet, Commit, FileChange

API = "https://api.github.com"
REPOSITORY_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+$")

MAX_ARCHIVE_BYTES = 60 * 1024 * 1024
MAX_EXPANDED_BYTES = 500 * 1024 * 1024
MAX_FILE_BYTES = 1024 * 1024
MAX_SOURCE_BYTES = 40 * 1024 * 1024
MAX_SOURCE_FILES = 5000
MAX_PR_FILES = 300
VENDORED = {"node_modules", "vendor", "dist", "build", ".next", "site-packages"}
STATUS = {"added": "added", "removed": "removed", "renamed": "renamed", "copied": "added"}


class GitHubError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def validate_name(full_name: str) -> str:
    if not REPOSITORY_NAME.match(full_name) or full_name.split("/")[1] in {".", ".."}:
        raise GitHubError("Use the form owner/repository.", 422)
    return full_name


class GitHubClient:
    def __init__(self, token: str | None = None, transport: httpx.BaseTransport | None = None):
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "changeguard",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.has_token = bool(token)
        self.http = httpx.Client(
            base_url=API, headers=headers, timeout=30, follow_redirects=True, transport=transport
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.http.close()

    def _check(self, response: httpx.Response) -> httpx.Response:
        if response.is_success:
            return response
        if response.status_code in (403, 429) and (
            response.headers.get("x-ratelimit-remaining") == "0" or response.status_code == 429
        ):
            hint = "" if self.has_token else " Set GITHUB_TOKEN to raise the limit."
            raise GitHubError(f"GitHub rate limit reached.{hint}", 429)
        if response.status_code == 404:
            raise GitHubError("Not found on GitHub, or the token cannot see it.", 404)
        if response.status_code in (401, 403):
            raise GitHubError("GitHub rejected the request. Check the token's permissions.", 403)
        raise GitHubError(f"GitHub request failed with status {response.status_code}.")

    def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        try:
            response = self.http.request(method, url, **kwargs)
        except httpx.HTTPError as error:
            raise GitHubError("Could not reach GitHub.") from error
        return self._check(response)

    def get(self, url: str, **params):
        return self._request("GET", url, params=params or None).json()

    def repository(self, full_name: str) -> dict:
        return self.get(f"/repos/{validate_name(full_name)}")

    def pull(self, full_name: str, number: int) -> dict:
        return self.get(f"/repos/{validate_name(full_name)}/pulls/{number}")

    def open_pulls(self, full_name: str, limit: int = 30) -> list[dict]:
        return self.get(
            f"/repos/{validate_name(full_name)}/pulls",
            state="open", sort="updated", direction="desc", per_page=limit,
        )  # fmt: skip

    def pull_files(self, full_name: str, number: int) -> tuple[list[dict], bool]:
        files: list[dict] = []
        for page in range(1, MAX_PR_FILES // 100 + 1):
            batch = self.get(
                f"/repos/{validate_name(full_name)}/pulls/{number}/files", per_page=100, page=page
            )
            files += batch
            if len(batch) < 100:
                return files, True
        return files, False

    def merge_base(self, full_name: str, base: str, head: str) -> str:
        compared = self.get(
            f"/repos/{validate_name(full_name)}/compare/{base}...{head}", per_page=1
        )
        return compared["merge_base_commit"]["sha"]

    def snapshot(
        self, full_name: str, sha: str, only: set[str] | None = None
    ) -> tuple[dict[str, str], bool]:
        """Source files at a commit (or just `only`), and whether none were skipped."""
        archive = io.BytesIO()
        try:
            with self.http.stream("GET", f"/repos/{validate_name(full_name)}/tarball/{sha}") as r:
                if not r.is_success:
                    r.read()
                    self._check(r)
                for chunk in r.iter_bytes():
                    archive.write(chunk)
                    if archive.tell() > MAX_ARCHIVE_BYTES:
                        return {}, False
        except httpx.HTTPError as error:
            raise GitHubError("Could not download the repository archive.") from error
        archive.seek(0)
        return read_archive(archive, only)

    def commits_for_path(self, full_name: str, path: str, sha: str, limit: int = 30) -> list:
        data = self.get(
            f"/repos/{validate_name(full_name)}/commits", path=path, sha=sha, per_page=limit
        )
        return [Commit(c["sha"], c["commit"]["message"]) for c in data]

    def post_comment(self, full_name: str, number: int, body: str) -> str:
        response = self._request(
            "POST",
            f"/repos/{validate_name(full_name)}/issues/{number}/comments",
            json={"body": body},
        )
        return response.json()["html_url"]


def read_archive(archive: io.BytesIO, only: set[str] | None = None) -> tuple[dict, bool]:
    """Read text files from a repository tarball without extracting it to disk."""
    files: dict[str, str] = {}
    complete = True
    expanded = kept = 0
    try:
        with tarfile.open(fileobj=archive, mode="r:gz") as tar:
            for member in tar:
                expanded += member.size
                if expanded > MAX_EXPANDED_BYTES:
                    return files, False
                if not member.isfile() or "/" not in member.name:
                    continue
                path = member.name.split("/", 1)[1]  # drop the "owner-repo-sha/" folder
                pure = PurePosixPath(path)
                if only is not None:
                    if path not in only:
                        continue
                elif (
                    pure.suffix not in SOURCE_SUFFIXES
                    or VENDORED & set(pure.parts)
                    or ".min." in pure.name
                ):
                    continue
                if (
                    member.size > MAX_FILE_BYTES
                    or kept + member.size > MAX_SOURCE_BYTES
                    or len(files) >= MAX_SOURCE_FILES
                ):
                    complete = False
                    continue
                kept += member.size
                files[path] = tar.extractfile(member).read().decode("utf-8", "replace")
    except (tarfile.TarError, OSError, EOFError) as error:
        raise GitHubError("The repository archive could not be read.") from error
    return files, complete


def fetch_change_set(
    client: GitHubClient, full_name: str, number: int, history_files: int = 8
) -> ChangeSet:
    pull = client.pull(full_name, number)
    head = pull["head"]["sha"]
    base = client.merge_base(full_name, pull["base"]["sha"], head)
    raw_files, all_listed = client.pull_files(full_name, number)
    files = [
        FileChange(
            path=f["filename"],
            status=STATUS.get(f["status"], "modified"),
            additions=f["additions"],
            deletions=f["deletions"],
            patch=f.get("patch"),
            old_path=f.get("previous_filename"),
        )
        for f in raw_files
    ]
    limitations = []
    if not all_listed:
        limitations.append(f"Only the first {MAX_PR_FILES} changed files were analyzed.")

    head_files, complete = client.snapshot(full_name, head)
    if not complete:
        limitations.append("The repository is too large for a complete snapshot.")
    base_paths = {f.base_path for f in files if f.status != "added"}
    base_files = client.snapshot(full_name, base, only=base_paths)[0] if base_paths else {}

    history: dict[str, list[Commit]] | None = {}
    source_files = [f for f in files if PurePosixPath(f.path).suffix in SOURCE_SUFFIXES]
    wanted = sorted(source_files or files, key=lambda f: -(f.additions + f.deletions))
    try:
        for file in wanted[:history_files]:
            history[file.base_path] = (
                [] if file.status == "added"
                else client.commits_for_path(full_name, file.base_path, base)
            )  # fmt: skip
    except GitHubError as error:
        history = None
        limitations.append(f"Commit history was not read: {error}")
    if history is not None and len(wanted) > history_files:
        limitations.append(f"History was read for the {history_files} most changed files only.")

    return ChangeSet(
        title=pull["title"],
        base_sha=base,
        head_sha=head,
        files=files,
        head_files=head_files,
        snapshot_complete=complete,
        base_files=base_files,
        history=history,
        number=number,
        author=(pull.get("user") or {}).get("login", ""),
        body=pull.get("body") or "",
        state="merged" if pull.get("merged_at") else pull.get("state", "open"),
        limitations=limitations,
    )
