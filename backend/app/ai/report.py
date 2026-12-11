"""Markdown rendering of a report, for pull request comments and the CLI."""

READINESS = {
    "ready": "Ready",
    "needs_review": "Needs review",
    "not_ready": "Not ready",
    "insufficient_evidence": "Insufficient evidence",
}


def _safe(text: str) -> str:
    """Names come from the repository: stop them from mentioning users or adding HTML."""
    return text.replace("<", "&lt;").replace("@", "@\u200b").replace("\n", " ")


def to_markdown(report: dict, explanation: dict) -> str:
    score = report["score"]
    lines = [
        "## ChangeGuard assessment",
        "",
        f"**Release readiness:** {READINESS[report['readiness']['status']]}",
        "",
        _safe(explanation["summary"]),
        "",
        "| Factor | Score | Basis |",
        "|---|---|---|",
    ]
    for factor in report["factors"]:
        value = "no data" if factor["value"] is None else f"{factor['value']:.0f}"
        reason = _safe(factor["reason"]).replace("|", "\\|")
        lines.append(f"| {factor['name']} | {value} | {reason} |")
    if report["recommendations"]:
        lines += ["", "### Recommended checks"]
        lines += [
            f"- **{r['priority']}**: {_safe(r['text'])}" for r in report["recommendations"][:8]
        ]
    if report["missing_evidence"]:
        lines += ["", "### Missing evidence"]
        lines += [f"- {_safe(item)}" for item in report["missing_evidence"]]
    lines += [
        "",
        (
            f"<sub>Commit {report['head_sha'][:10]}, engine {report['engine_version']}, evidence "
            f"coverage {score['evidence_coverage']:.0%}. This is not a prediction that the change "
            "will or will not fail.</sub>"
        ),
    ]
    return "\n".join(lines)
