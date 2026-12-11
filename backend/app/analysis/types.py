"""Input to the analysis pipeline, independent of where the change came from."""

from dataclasses import dataclass, field


@dataclass
class FileChange:
    path: str
    status: str  # added | modified | removed | renamed
    additions: int = 0
    deletions: int = 0
    patch: str | None = None  # None for binary or oversized diffs
    old_path: str | None = None

    @property
    def base_path(self) -> str:
        return self.old_path or self.path


@dataclass
class Commit:
    sha: str
    message: str


@dataclass
class ChangeSet:
    title: str
    base_sha: str
    head_sha: str
    files: list[FileChange]
    # Text files of the repository at the head commit. None: no snapshot available.
    head_files: dict[str, str] | None
    # False when head_files holds only part of the repository.
    snapshot_complete: bool = field(default=True, kw_only=True)
    # Base versions of the changed files.
    base_files: dict[str, str] = field(default_factory=dict)
    # Earlier commits per changed file (by base path). None: history unavailable.
    history: dict[str, list[Commit]] | None = None
    number: int | None = None
    author: str = ""
    body: str = ""
    state: str = "open"
    limitations: list[str] = field(default_factory=list)
