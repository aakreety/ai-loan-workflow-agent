"""Reasoning providers for the review agent.

- RuleBasedProvider: deterministic, needs no API key (default; used in tests/CI).
- OpenAIProvider: LLM with tool calling against any OpenAI-compatible endpoint.
"""

from __future__ import annotations

import json
import os
from typing import Protocol

import httpx

from ..models import Decision, LoanApplication, Recommendation
from .tools import TOOL_SPECS, TOOLS, calculate_dti, check_documents, lookup_policy

SYSTEM_PROMPT = """You are a loan review assistant for a lending operations team.
Use the tools to check documents, affordability and policy for the application.
You only RECOMMEND; a human makes the final decision.
Reply with JSON only, matching:
{"decision": "APPROVE" | "REJECT" | "NEEDS_INFO", "confidence": 0-1,
 "reasons": [short strings citing the numbers you used],
 "missing_documents": [strings], "requires_human": true|false}
If any required document is missing, the decision must be NEEDS_INFO."""


class Provider(Protocol):
    name: str

    def review(self, app: LoanApplication) -> Recommendation: ...


class RuleBasedProvider:
    name = "rule-based"

    def review(self, app: LoanApplication) -> Recommendation:
        docs = check_documents(app)
        afford = calculate_dti(app)
        policy = lookup_policy(app)

        if docs["missing"]:
            return Recommendation(
                decision=Decision.NEEDS_INFO,
                confidence=1.0,
                reasons=[f"Missing required documents: {', '.join(docs['missing'])}"],
                missing_documents=docs["missing"],
            )

        reasons: list[str] = []
        if app.credit_score < policy["min_credit_score"]:
            reasons.append(f"Credit score {app.credit_score} is below minimum {policy['min_credit_score']}")
        if afford["debt_to_income"] > policy["max_dti"]:
            reasons.append(f"DTI {afford['debt_to_income']:.0%} exceeds max {policy['max_dti']:.0%}")
        lti = afford["loan_to_income"]
        if lti is not None and lti > policy["max_loan_to_income"]:
            reasons.append(f"Loan-to-income {lti}x exceeds max {policy['max_loan_to_income']}x")

        if reasons:
            return Recommendation(decision=Decision.REJECT, confidence=0.85, reasons=reasons)

        # Lower confidence as DTI approaches the limit.
        headroom = 1 - afford["debt_to_income"] / policy["max_dti"]
        confidence = round(min(0.95, 0.6 + headroom), 2)
        return Recommendation(
            decision=Decision.APPROVE,
            confidence=confidence,
            reasons=[
                "All required documents provided",
                f"Credit score {app.credit_score} meets policy",
                f"DTI {afford['debt_to_income']:.0%} within {policy['max_dti']:.0%} limit "
                f"(new payment ${afford['new_monthly_payment']:,.2f}/mo)",
            ],
            requires_human=confidence < 0.8,
        )


class OpenAIProvider:
    """Tool-calling loop against an OpenAI-compatible Chat Completions API."""

    name = "openai"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        base_url: str | None = None,
        client: httpx.Client | None = None,
        max_steps: int = 6,
    ) -> None:
        self.model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")
        base = base_url or os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.client = client or httpx.Client(base_url=base, headers={"Authorization": f"Bearer {key}"}, timeout=30)
        self.max_steps = max_steps

    def review(self, app: LoanApplication) -> Recommendation:
        facts = app.model_dump(
            include={
                "applicant_name",
                "loan_amount",
                "term_months",
                "annual_income",
                "monthly_debt",
                "credit_score",
                "purpose",
                "documents",
            }
        )
        messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Application:\n{json.dumps(facts)}"},
        ]
        for _ in range(self.max_steps):
            resp = self.client.post(
                "/chat/completions",
                json={
                    "model": self.model,
                    "messages": messages,
                    "tools": TOOL_SPECS,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                },
            )
            resp.raise_for_status()
            msg = resp.json()["choices"][0]["message"]
            messages.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                return Recommendation.model_validate_json(msg["content"])
            for call in calls:
                fn = TOOLS.get(call["function"]["name"])
                result = fn(app) if fn else {"error": "unknown tool"}
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
        raise RuntimeError("Agent did not finish within the step limit")


def provider_from_env() -> Provider:
    if os.getenv("LLM_PROVIDER", "").lower() == "openai" and os.getenv("OPENAI_API_KEY"):
        return OpenAIProvider()
    return RuleBasedProvider()
