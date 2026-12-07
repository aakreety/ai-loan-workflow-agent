"""Domain models for the loan workflow."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(UTC)


class LoanStatus(StrEnum):
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    NEEDS_INFO = "NEEDS_INFO"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class Decision(StrEnum):
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    NEEDS_INFO = "NEEDS_INFO"


class LoanApplicationCreate(BaseModel):
    applicant_name: str = Field(min_length=1, max_length=120)
    loan_amount: float = Field(gt=0)
    term_months: int = Field(gt=0, le=480)
    annual_income: float = Field(ge=0)
    monthly_debt: float = Field(ge=0)
    credit_score: int = Field(ge=300, le=850)
    purpose: str = Field(default="personal", max_length=60)
    documents: list[str] = Field(default_factory=list)


class Recommendation(BaseModel):
    """Structured output the review agent must return."""

    decision: Decision
    confidence: float = Field(ge=0, le=1)
    reasons: list[str] = Field(min_length=1)
    missing_documents: list[str] = Field(default_factory=list)
    requires_human: bool = True


class LoanApplication(LoanApplicationCreate):
    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    status: LoanStatus = LoanStatus.SUBMITTED
    recommendation: Recommendation | None = None
    decided_by: str | None = None
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class WorkflowEvent(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    application_id: str
    type: str
    actor: str
    data: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=utcnow)


class HumanDecision(BaseModel):
    decision: Decision
    reviewer: str = Field(min_length=1, max_length=80)
    note: str | None = Field(default=None, max_length=500)
