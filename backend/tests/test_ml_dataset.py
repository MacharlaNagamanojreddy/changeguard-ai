import importlib.util
import os
import subprocess
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "build_dataset", Path(__file__).resolve().parents[2] / "ml" / "build_dataset.py"
)
build_dataset = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build_dataset)


def commit(repo, date, message, files):
    for name, content in files.items():
        (repo / name).write_text(content)
    env = os.environ | {
        "GIT_AUTHOR_DATE": date,
        "GIT_COMMITTER_DATE": date,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    for args in (["add", "-A"], ["commit", "-qm", message]):
        subprocess.run(["git", "-C", repo, *args], check=True, env=env)


def test_only_the_commit_that_wrote_the_defect_is_labelled(tmp_path):
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    first = 'def half(x):\n    """Retruns half."""\n    return x // 2\n'
    commit(tmp_path, "2020-01-01T00:00:00Z", "Add half", {"half.py": first})
    commit(tmp_path, "2020-01-02T00:00:00Z", "Add one", {"one.py": "ONE = 1\n"})
    typo = first.replace("Retruns", "Returns")
    commit(tmp_path, "2020-01-03T00:00:00Z", "Reword half", {"half.py": typo})
    fixed = typo.replace("x // 2", "x / 2")
    commit(tmp_path, "2020-02-01T00:00:00Z", "Fix rounding in half", {"half.py": fixed})
    commit(tmp_path, "2022-01-01T00:00:00Z", "Add two", {"two.py": "TWO = 2\n"})

    rows = build_dataset.build(tmp_path)

    # The last commit is too recent for its label to be known.
    assert [r["label"] for r in rows] == [1, 0, 0, 0]
    assert build_dataset.docstring_lines(first) == {2}
