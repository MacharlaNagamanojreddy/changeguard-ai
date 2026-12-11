"""Past fixes and recorded incidents for the files being changed."""

import re

from app.analysis.types import Commit

FIX_PATTERN = re.compile(
    r"\b(fix|fixes|fixed|bug|bugfix|hotfix|regression|revert|reverts)\b", re.IGNORECASE
)
# "Fix typo" and release housekeeping are not evidence that code was defective.
NOT_A_DEFECT = re.compile(
    r"\b(typos?|spelling|grammar|docs?|docstrings?|documentation|comments?|lint(ing)?|flake8|"
    r"whitespace|formatting|changelog)\b|\b(bugfix|maintenance) (release|branch)\b",
    re.IGNORECASE,
)


def is_fix(message: str) -> bool:
    """Heuristic: judged from the commit subject line only."""
    subject = message.split("\n", 1)[0]
    return bool(FIX_PATTERN.search(subject)) and not NOT_A_DEFECT.search(subject)


def summarize(
    history: dict[str, list[Commit]] | None, paths: list[str], incidents: list[dict]
) -> dict:
    files = {}
    for path in paths:
        commits = (history or {}).get(path)
        linked = [i for i in incidents if path in i["files"]]
        if commits is None and not linked:
            continue
        fixes = [c for c in commits or [] if is_fix(c.message)]
        files[path] = {
            "commits": len(commits) if commits is not None else None,
            "fixes": len(fixes),
            "recent_fixes": [
                {"sha": c.sha[:10], "subject": c.message.split("\n", 1)[0][:120]} for c in fixes[:3]
            ],
            "incidents": [{"id": i["id"], "title": i["title"]} for i in linked],
        }
    return {"available": history is not None, "files": files}
