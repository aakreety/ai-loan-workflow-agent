import json

import httpx
import pytest

from app.agent import OpenAIProvider, ReviewAgent, RuleBasedProvider
from app.agent.tools import calculate_dti, check_documents, monthly_payment
from app.models import Decision, LoanApplication, Recommendation


def make_app(**overrides) -> LoanApplication:
    base = dict(
        applicant_name="Test User",
        loan_amount=20_000,
        term_months=48,
        annual_income=90_000,
        monthly_debt=400,
        credit_score=750,
        documents=["id_proof", "income_proof"],
    )
    base.update(overrides)
    return LoanApplication(**base)


def test_monthly_payment_matches_amortization_formula():
    assert monthly_payment(10_000, 0.12, 12) == pytest.approx(888.49, abs=0.01)


def test_check_documents_scales_with_amount():
    assert check_documents(make_app(loan_amount=60_000))["missing"] == ["bank_statements", "tax_returns"]


def test_dti_includes_new_payment():
    result = calculate_dti(make_app())
    assert result["debt_to_income"] > 400 / 7_500


def test_rule_based_approves_strong_application():
    rec = RuleBasedProvider().review(make_app())
    assert rec.decision == Decision.APPROVE


def test_rule_based_rejects_low_credit():
    rec = RuleBasedProvider().review(make_app(credit_score=580))
    assert rec.decision == Decision.REJECT
    assert any("Credit score" in r for r in rec.reasons)


def test_rule_based_requests_missing_documents():
    rec = RuleBasedProvider().review(make_app(documents=["id_proof"]))
    assert rec.decision == Decision.NEEDS_INFO
    assert rec.missing_documents == ["income_proof"]


class ApprovesEverything:
    name = "overconfident"

    def review(self, app):
        return Recommendation(decision=Decision.APPROVE, confidence=0.99, reasons=["looks fine"], requires_human=False)


class Broken:
    name = "broken"

    def review(self, app):
        raise ValueError("model returned invalid JSON")


def test_guardrail_blocks_approval_with_missing_documents():
    rec, _ = ReviewAgent(ApprovesEverything()).review(make_app(documents=[]))
    assert rec.decision == Decision.NEEDS_INFO


def test_failed_provider_falls_back_and_requires_human():
    rec, meta = ReviewAgent(Broken()).review(make_app())
    assert meta["provider"] == "broken->fallback"
    assert rec.requires_human is True


def test_openai_provider_runs_tool_loop():
    """Simulate a model that calls two tools, then returns a JSON recommendation."""
    responses = iter(
        [
            {
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "check_documents", "arguments": "{}"}},
                    {"id": "c2", "type": "function", "function": {"name": "calculate_dti", "arguments": "{}"}},
                ]
            },
            {
                "content": json.dumps(
                    {
                        "decision": "APPROVE",
                        "confidence": 0.9,
                        "reasons": ["DTI 13% within limit"],
                        "requires_human": False,
                    }
                )
            },
        ]
    )
    seen_tool_results = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen_tool_results.extend(m for m in body["messages"] if m.get("role") == "tool")
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", **next(responses)}}]})

    client = httpx.Client(base_url="https://llm.test", transport=httpx.MockTransport(handler))
    rec = OpenAIProvider(api_key="test", client=client).review(make_app())

    assert rec.decision == Decision.APPROVE
    assert {m["tool_call_id"] for m in seen_tool_results} == {"c1", "c2"}
