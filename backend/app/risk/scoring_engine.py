"""Deterministic weighted score. See docs/risk-scoring.md."""

WEIGHTS = {
    "complexity": 0.15,
    "dependency": 0.20,
    "testing": 0.20,
    "history": 0.15,
    "criticality": 0.15,
    "size": 0.15,
}


def category(score: float) -> str:
    score = round(score, 6)  # remove floating point noise at the boundaries
    if score < 30:
        return "Low"
    if score < 50:
        return "Moderate"
    if score < 75:
        return "High"
    return "Critical"


def score(values: dict[str, float | None]) -> dict:
    """Combine component values. None means "no data", which is not zero."""
    known = {key: value for key, value in values.items() if value is not None}
    coverage = round(sum(WEIGHTS[key] for key in known), 6)
    lower = sum(WEIGHTS[key] * value for key, value in known.items())
    upper = lower + 100 * (1 - coverage)
    estimate = lower / coverage if coverage else None
    determined = category(lower) == category(upper)
    return {
        "estimate": None if estimate is None else round(estimate, 2),
        "lower": round(lower, 2),
        "upper": round(upper, 2),
        "evidence_coverage": round(coverage, 2),
        "category": None if estimate is None else category(estimate),
        "determined": determined,
    }
