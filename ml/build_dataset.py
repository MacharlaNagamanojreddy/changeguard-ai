"""Build a bug-introducing-commit dataset from a local Git clone (SZZ method).

    cd backend && uv run python -I ../ml/build_dataset.py /path/to/clone ../ml/datasets/name.csv

Features use only what was known when the commit was made. A commit is labelled 1
when a later fix, within WINDOW_DAYS, removed or changed a line it had written.
Author addresses are used in memory to count experience and are never written out.
"""

import argparse
import csv
import io
import math
import re
import subprocess
import sys
import tokenize
from collections import defaultdict, deque
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.analysis.diff_analyzer import HUNK, classify, is_test_file
from app.analysis.history_analyzer import is_fix
from app.risk import feature_extractor, scoring_engine

DAY = 86400
WINDOW_DAYS = 180
HISTORY_DEPTH = 30  # the product also reads the last 30 commits of a file
MAX_FILES = 30  # larger commits are imports or reformats, which mislead SZZ

FEATURES = [
    "lines_added", "lines_deleted", "files", "directories", "subsystems", "entropy",
    "source_files", "test_files", "is_fix", "prior_authors", "days_since_change",
    "prior_changes", "prior_fixes", "author_commits", "criticality",
]  # fmt: skip
COLUMNS = ["sha", "time", *FEATURES, "rule_score", "label", "fix_time"]


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=off", *args],
        capture_output=True,
        check=True,
    )
    return result.stdout.decode("utf-8", "replace")


def read_log(repo: Path):
    """Non-merge commits, parents first, with (added, deleted, old_path, new_path) per file."""
    out = git(
        repo, "log", "--no-merges", "--reverse", "--date-order", "-M", "--numstat", "-z",
        "--format=%x01%H%x02%ct%x02%ae%x02%s%x03",
    )  # fmt: skip
    for record in out.split("\x01")[1:]:
        header, _, body = record.partition("\x03")
        sha, time, author, subject = header.split("\x02", 3)
        fields = iter(body.lstrip("\0\n").split("\0"))
        files = []
        for entry in fields:
            parts = entry.lstrip("\n").split("\t", 2)
            if len(parts) != 3:
                continue
            added, deleted, path = parts
            old = path
            if not path:  # a rename: the two paths follow as separate fields
                old, path = next(fields), next(fields)
            # "-" marks a binary file
            files.append((int(added) if added != "-" else 0,
                          int(deleted) if deleted != "-" else 0, old, path))  # fmt: skip
        yield sha, int(time), author, subject, files


def is_source(path: str) -> bool:
    return (
        path.endswith(".py") and not is_test_file(path) and "docs" not in PurePosixPath(path).parts
    )


def features(files, subject, time, author, history, author_commits):
    lines = [a + d for a, d, _, _ in files]
    total = sum(lines)
    entropy = 0.0
    if len(files) > 1 and total:
        entropy = -sum(n / total * math.log2(n / total) for n in lines if n) / math.log2(len(files))
    past = [history[old] for _, _, old, _ in files if old in history]
    authors = set().union(*(p["authors"] for p in past)) if past else set()
    changes = set().union(*(p["commits"] for p in past)) if past else set()
    ages = [(time - p["last"]) / DAY for p in past]
    prior_fixes = max((sum(p["recent"]) for p in past), default=0)

    changed = [
        {"path": new, "additions": a, "deletions": d, "types": classify(new)}
        for a, d, _, new in files
    ]
    criticality = feature_extractor.criticality(changed, [])[0]
    rule = scoring_engine.score({
        "complexity": None,  # needs a full snapshot of every commit
        "dependency": None,
        "testing": None,  # no historical coverage reports
        "history": feature_extractor.clamp(20 * prior_fixes),
        "criticality": criticality,
        "size": feature_extractor.size(changed)[0],
    })  # fmt: skip
    row = {
        "lines_added": sum(a for a, _, _, _ in files),
        "lines_deleted": sum(d for _, d, _, _ in files),
        "files": len(files),
        "directories": len({str(PurePosixPath(p).parent) for *_, p in files}),
        "subsystems": len({PurePosixPath(p).parts[0] for *_, p in files}),
        "entropy": round(entropy, 4),
        "source_files": sum(is_source(p) for *_, p in files),
        "test_files": sum(is_test_file(p) for *_, p in files),
        "is_fix": int(is_fix(subject)),
        "prior_authors": len(authors),
        "days_since_change": round(sum(ages) / len(ages), 2) if ages else 0,
        "prior_changes": len(changes),
        "prior_fixes": prior_fixes,
        "author_commits": author_commits.get(author, 0),
        "criticality": criticality,
    }
    return row, rule["estimate"]


def record(files, sha, time, author, subject, history, author_commits):
    for _, _, old, new in files:
        state = history.pop(old, None) or {
            "authors": set(), "commits": set(), "recent": deque(maxlen=HISTORY_DEPTH), "last": time,
        }  # fmt: skip
        state["authors"].add(author)
        state["commits"].add(sha)
        state["recent"].append(is_fix(subject))
        state["last"] = time
        history[new] = state
    author_commits[author] += 1


def docstring_lines(source: str) -> set[int]:
    """Lines of strings that stand alone as statements. Works for old Python 2 files too."""
    lines: set[int] = set()
    starts_statement, candidate = True, None
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type in (tokenize.COMMENT, tokenize.NL):
                continue
            if candidate and token.type in (tokenize.NEWLINE, tokenize.ENDMARKER):
                lines.update(range(candidate.start[0], candidate.end[0] + 1))
            candidate = token if starts_statement and token.type == tokenize.STRING else None
            starts_statement = token.type in (tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT)
    except (tokenize.TokenError, SyntaxError):
        pass  # keep what was found before the unreadable part
    return lines


def removed_code_lines(repo: Path, sha: str, old: str, new: str) -> list[int]:
    """Old line numbers of code (not blank, comment or docstring) that a commit changed."""
    diff = git(
        repo, "diff", "-U0", "-w", "-M", "--no-ext-diff", "--no-textconv",
        f"{sha}^", sha, "--", *dict.fromkeys([old, new]),
    )  # fmt: skip
    lines, number = [], None
    for line in diff.split("\n"):
        header = HUNK.match(line)
        if header:
            number = int(header[1])
        elif number is not None and line.startswith("-"):
            text = line[1:].strip()
            if text and not text.startswith("#"):
                lines.append(number)
            number += 1
    if not lines:
        return lines
    documented = docstring_lines(git(repo, "show", "--no-textconv", f"{sha}^:{old}"))
    return [n for n in lines if n not in documented]


def blame(repo: Path, revision: str, path: str, lines: list[int]) -> set[str]:
    ranges = []
    for number in lines:
        if ranges and ranges[-1][1] == number - 1:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    args = [part for start, end in ranges for part in ("-L", f"{start},{end}")]
    out = git(repo, "blame", "-w", "--porcelain", *args, revision, "--", path)
    return set(re.findall(r"^([0-9a-f]{40}) \d+ \d+", out, re.MULTILINE))


def build(repo: Path) -> list[dict]:
    rows: dict[str, dict] = {}
    history: dict[str, dict] = {}
    author_commits: dict[str, int] = defaultdict(int)
    fixes = []
    for sha, time, author, subject, files in read_log(repo):
        if files and len(files) <= MAX_FILES:
            # Only commits that write source lines can later be blamed.
            if any(is_source(new) and added for added, _, _, new in files):
                values, rule = features(files, subject, time, author, history, author_commits)
                rows[sha] = {"sha": sha, "time": time, **values, "rule_score": rule,
                             "label": 0, "fix_time": ""}  # fmt: skip
            if is_fix(subject):
                sources = [(old, new) for _, d, old, new in files if is_source(old) and d]
                if sources:
                    fixes.append((sha, time, sources))
        record(files, sha, time, author, subject, history, author_commits)

    for index, (sha, time, sources) in enumerate(fixes, 1):
        for old, new in sources:
            lines = removed_code_lines(repo, sha, old, new)
            if not lines:
                continue
            for origin in blame(repo, f"{sha}^", old, lines):
                row = rows.get(origin)
                if row and 0 <= time - row["time"] <= WINDOW_DAYS * DAY:
                    row["label"] = 1
                    row["fix_time"] = min(time, row["fix_time"] or time)
        if index % 100 == 0:
            print(f"  blamed {index}/{len(fixes)} fix commits", file=sys.stderr)

    head_time = int(git(repo, "log", "-1", "--format=%ct").strip())
    # A commit younger than the window may still be fixed: its label is not known yet.
    mature = [r for r in rows.values() if r["time"] <= head_time - WINDOW_DAYS * DAY]
    positives = sum(r["label"] for r in mature)
    print(
        f"{repo.name} at {git(repo, 'rev-parse', '--short=10', 'HEAD').strip()}: "
        f"{len(fixes)} fix commits, {len(mature)} labelled commits, "
        f"{positives} bug-introducing ({100 * positives / len(mature):.1f}%), "
        f"{len(rows) - len(mature)} too recent to label"
    )
    return sorted(mature, key=lambda r: (r["time"], r["sha"]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = build(args.repo.resolve())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
