"""Analyze a change from the command line. Nothing is stored or posted.

python -m app.cli local PATH BASE HEAD [--coverage FILE] [--junit FILE]
python -m app.cli github owner/repository NUMBER
"""

import argparse
import json
import sys
from pathlib import Path

from app.ai.explanation import explain
from app.ai.llm_provider import OllamaProvider
from app.ai.report import to_markdown
from app.analysis import test_analyzer
from app.analysis.pipeline import analyze
from app.config import get_settings
from app.integrations.github.client import GitHubClient, GitHubError, fetch_change_set
from app.integrations.local_git import change_set_from_repo


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--coverage", type=Path, help="Cobertura XML or LCOV for the head commit")
    common.add_argument("--junit", type=Path, help="JUnit XML for the head commit")
    common.add_argument("--json", action="store_true", help="print the full report as JSON")
    common.add_argument("--llm", action="store_true", help="explain with the local Ollama model")
    parser = argparse.ArgumentParser(prog="changeguard", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="source", required=True)
    local = commands.add_parser("local", parents=[common])
    local.add_argument("path")
    local.add_argument("base")
    local.add_argument("head")
    github = commands.add_parser("github", parents=[common])
    github.add_argument("repository")
    github.add_argument("number", type=int)
    args = parser.parse_args(argv)
    settings = get_settings()

    try:
        if args.source == "local":
            change = change_set_from_repo(args.path, args.base, args.head)
        else:
            with GitHubClient(settings.github_token) as client:
                change = fetch_change_set(client, args.repository, args.number)
        report = analyze(
            change,
            coverage=args.coverage and test_analyzer.parse_coverage(args.coverage.read_bytes()),
            junit=args.junit and test_analyzer.parse_junit(args.junit.read_bytes()),
        )
    except (GitHubError, test_analyzer.EvidenceError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    provider = None
    if args.llm:
        provider = OllamaProvider(settings.ollama_url, settings.ollama_model)
    explanation = explain(report, provider)
    if args.json:
        print(json.dumps({"report": report, "explanation": explanation}, indent=2))
    else:
        print(f"# {change.title}\n")
        print(to_markdown(report, explanation))
        for point in explanation["points"] if args.llm else []:
            print(f"- {point['text']} [{', '.join(point['evidence'])}]")
        if explanation["note"]:
            print(f"\n{explanation['note']} Model: {explanation['provider']}.")
        for limitation in report["limitations"]:
            print(f"Limitation: {limitation}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
