import pytest

from app.ai.explanation import explain, template_explanation
from app.ai.llm_provider import LLMError
from app.ai.report import to_markdown
from app.risk.scoring_engine import WEIGHTS, category, score

EXAMPLE = {"complexity": 65, "dependency": 85, "testing": 90, "history": 55,
           "criticality": 80, "size": 60}  # fmt: skip


def test_worked_example_is_74_not_76():
    result = score(EXAMPLE)
    assert (result["estimate"], result["category"], result["determined"]) == (74, "High", True)


def test_missing_component_gives_a_range():
    result = score({**EXAMPLE, "history": None})
    assert (result["lower"], result["upper"], result["evidence_coverage"]) == (65.75, 80.75, 0.85)
    assert result["determined"] is False


def test_no_evidence_means_no_estimate():
    result = score(dict.fromkeys(WEIGHTS))
    assert result["estimate"] is None and result["category"] is None


@pytest.mark.parametrize(
    "value, expected",
    [(0, "Low"), (29.9, "Low"), (30, "Moderate"), (50, "High"), (75, "Critical")],
)
def test_category_boundaries(value, expected):
    assert category(value) == expected
    assert category(score(dict.fromkeys(WEIGHTS, value))["estimate"]) == expected


class FakeProvider:
    name = "fake"

    def __init__(self, answer):
        self.answer = answer

    def generate_json(self, prompt, schema):
        if isinstance(self.answer, Exception):
            raise self.answer
        self.prompt = prompt
        return self.answer


@pytest.fixture
def report(run_scenario):
    return run_scenario("auth-change")


def test_only_grounded_points_survive(report):
    symbol = next(e["id"] for e in report["evidence"] if e["kind"] == "symbol")
    provider = FakeProvider(
        {
            "summary": "Token verification changed.",
            "points": [
                {"text": "Check verify_token in app/auth/tokens.py.", "evidence": [symbol]},
                {"text": "No citation.", "evidence": []},
                {"text": "Made-up id.", "evidence": ["E999"]},
                {"text": "See app/auth/passwords.py.", "evidence": [symbol]},
                {"text": "Coverage fell to 12 percent.", "evidence": [symbol]},
                {"text": "This is a critical risk.", "evidence": [symbol]},
            ],
        }
    )
    result = explain(report, provider)
    assert [p["text"] for p in result["points"]] == ["Check verify_token in app/auth/tokens.py."]
    assert result["rejected"] == 5


def test_ungrounded_answer_falls_back_to_template(report):
    provider = FakeProvider({"summary": "x", "points": [{"text": "y", "evidence": ["E999"]}]})
    result = explain(report, provider)
    assert result["provider"] == "template" and result["note"]


def test_model_failure_falls_back_to_template(report):
    result = explain(report, FakeProvider(LLMError("offline")))
    assert result["points"] == template_explanation(report)["points"]
    assert "offline" in result["note"]


def test_prompt_excludes_pull_request_text(run_scenario, report):
    provider = FakeProvider({"summary": "s", "points": []})
    explain(report, provider)
    assert "Allow service accounts" not in provider.prompt  # the commit/PR title


def test_markdown_cannot_mention_users(report):
    report["recommendations"][0]["text"] = "Ping @everyone <img>"
    markdown = to_markdown(report, template_explanation(report))
    assert "@everyone" not in markdown and "<img>" not in markdown


def test_missing_coverage_cannot_be_reported_as_untested(run_scenario, report):
    symbol = next(e["id"] for e in report["evidence"] if e["kind"] == "symbol")
    answer = {
        "summary": "Risky because of a lack of testing coverage.",
        "points": [
            {"text": "verify_token is untested.", "evidence": [symbol]},
            {"text": "Upload a coverage report for verify_token.", "evidence": [symbol]},
        ],
    }
    result = explain(report, FakeProvider(answer))
    assert [p["text"] for p in result["points"]] == ["Upload a coverage report for verify_token."]
    assert "lack" not in result["summary"]
