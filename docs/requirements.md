# ChangeGuard AI: requirements (v1.0)

## Goal

Before a pull request is merged, produce an evidence-based risk assessment that answers:

1. What changed?
2. Which modules or services could be affected?
3. What could break?
4. Which tests should be run?
5. Why is the change considered risky?
6. Is there enough evidence to release?

## In scope for v1.0

| # | Capability | Done when |
|---|---|---|
| M1 | Connect a GitHub repository | PR metadata loads |
| M2 | Diff and symbol analysis | Changed files and symbols are extracted correctly |
| M3 | Dependency impact | Known relationships in fixture repositories are found |
| M4 | Test and coverage evidence | JUnit and coverage reports can be ingested |
| M5 | Rules-based risk score | Same inputs give the same score, with traceable factors |
| M6 | AI explanation | Every claim cites a stored evidence record |
| M7 | Dashboard | A complete PR report is displayed |
| M8 | Release | End-to-end tests, deployment and docs work |

Sign-up, login and organization roles are required for M7 and M8. The original
roadmap has no phase for them, so they are tracked here as part of Phase 8.

Later: PR comments (after the core workflow), supervised ML (after labelled
data), Java/C#/Go, billing, autonomous agents.

Languages: Python first, then JavaScript and TypeScript.

## Rules that always apply

- The deterministic engine calculates the score. The LLM only explains it.
- Missing evidence is reported as missing. It is never counted as safe or as failed.
- Repository code is never executed by the backend.
- Repository content, commit messages and PR descriptions are untrusted input,
  including when they are passed to an LLM.
- All data access is scoped to an organization.
- No prediction-accuracy claims without a labelled dataset and held-out evaluation.
