"""Build a ChangeSet from a git repository on disk (CLI, demo data and tests)."""

import subprocess
from pathlib import Path, PurePosixPath

from app.analysis.diff_analyzer import SOURCE_SUFFIXES
from app.analysis.types import ChangeSet, Commit, FileChange


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=off", *args],
        capture_output=True, check=True, text=True, errors="replace",
    ).stdout  # fmt: skip


def _resolve(repo: Path, ref: str) -> str:
    return git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()


def _show(repo: Path, sha: str, path: str) -> str:
    return git(repo, "show", f"{sha}:{path}")


def change_set_from_repo(
    repo: str | Path, base: str, head: str, title: str = "", history_limit: int = 30
) -> ChangeSet:
    repo = Path(repo)
    head = _resolve(repo, head)
    base = git(repo, "merge-base", _resolve(repo, base), head).strip()

    entries = git(repo, "diff", "--name-status", "-z", "--find-renames", base, head).split("\0")
    files: list[FileChange] = []
    index = 0
    while index < len(entries) and entries[index]:
        code = entries[index][0]
        old_path = None
        if code in "RC":
            old_path, path = entries[index + 1], entries[index + 2]
            index += 3
        else:
            path = entries[index + 1]
            index += 2
        status = {"A": "added", "D": "removed", "R": "renamed", "C": "added"}.get(code, "modified")
        paths = [old_path, path] if old_path else [path]
        diff = git(repo, "diff", "--find-renames", base, head, "--", *paths)
        start = diff.find("\n@@")
        patch = diff[start + 1 :] if start >= 0 else None
        lines = (patch or "").split("\n")
        files.append(
            FileChange(
                path=path,
                status=status,
                additions=sum(line.startswith("+") for line in lines),
                deletions=sum(line.startswith("-") for line in lines),
                patch=patch,
                old_path=old_path if status == "renamed" else None,
            )
        )

    tracked = git(repo, "ls-tree", "-r", "-z", "--name-only", head).split("\0")
    head_files = {
        path: _show(repo, head, path)
        for path in tracked
        if path and PurePosixPath(path).suffix in SOURCE_SUFFIXES
    }
    base_files = {f.base_path: _show(repo, base, f.base_path) for f in files if f.status != "added"}
    history = {}
    for file in files:
        log = git(
            repo, "log", base, f"-n{history_limit}", "--format=%H%x00%s", "--", file.base_path
        )
        history[file.base_path] = [Commit(*line.split("\0", 1)) for line in log.splitlines()]

    return ChangeSet(
        title=title or git(repo, "log", "-1", "--format=%s", head).strip(),
        base_sha=base,
        head_sha=head,
        files=files,
        head_files=head_files,
        base_files=base_files,
        history=history,
        author=git(repo, "log", "-1", "--format=%an", head).strip(),
    )
