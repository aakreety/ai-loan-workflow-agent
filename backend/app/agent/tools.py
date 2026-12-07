"""Deterministic tools the review agent can call. Keeping the math and policy in
plain code (not in the prompt) makes the agent auditable and testable."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..models import LoanApplication

POLICY = {
    "max_dti": 0.43,
    "min_credit_score": 620,
    "prime_credit_score": 740,
    "max_loan_to_income": 5.0,
}

BASE_DOCUMENTS = ["id_proof", "income_proof"]


def annual_rate_for(credit_score: int) -> float:
    if credit_score >= POLICY["prime_credit_score"]:
        return 0.065
    if credit_score >= POLICY["min_credit_score"]:
        return 0.085
    return 0.12


def monthly_payment(principal: float, annual_rate: float, months: int) -> float:
    r = annual_rate / 12
    if r == 0:
        return principal / months
    return principal * r / (1 - (1 + r) ** -months)


def required_documents(app: LoanApplication) -> list[str]:
    docs = list(BASE_DOCUMENTS)
    if app.loan_amount >= 25_000:
        docs.append("bank_statements")
    if app.loan_amount >= 50_000:
        docs.append("tax_returns")
    return docs


# Tool implementations -------------------------------------------------------


def check_documents(app: LoanApplication) -> dict[str, Any]:
    required = required_documents(app)
    missing = [d for d in required if d not in app.documents]
    return {"required": required, "provided": app.documents, "missing": missing}


def calculate_dti(app: LoanApplication) -> dict[str, Any]:
    rate = annual_rate_for(app.credit_score)
    payment = monthly_payment(app.loan_amount, rate, app.term_months)
    monthly_income = app.annual_income / 12
    dti = (app.monthly_debt + payment) / monthly_income if monthly_income else float("inf")
    return {
        "annual_rate": rate,
        "new_monthly_payment": round(payment, 2),
        "monthly_income": round(monthly_income, 2),
        "debt_to_income": round(dti, 3),
        "loan_to_income": round(app.loan_amount / app.annual_income, 2) if app.annual_income else None,
    }


def lookup_policy(app: LoanApplication) -> dict[str, Any]:
    return dict(POLICY)


TOOLS: dict[str, Callable[[LoanApplication], dict[str, Any]]] = {
    "check_documents": check_documents,
    "calculate_dti": calculate_dti,
    "lookup_policy": lookup_policy,
}

# JSON schemas in OpenAI tool-calling format. The application id is bound by the
# agent, so the model cannot ask about a different application.
TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    }
    for name, desc in [
        ("check_documents", "List required, provided and missing documents for this application."),
        ("calculate_dti", "Compute the new monthly payment, debt-to-income and loan-to-income ratios."),
        ("lookup_policy", "Return the lending policy thresholds."),
    ]
]
