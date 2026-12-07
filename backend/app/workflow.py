"""Loan workflow state machine.

Every status change goes through `transition`, which validates the move against
ALLOWED_TRANSITIONS and publishes an event, so the audit trail is always complete.
"""

from __future__ import annotations

from .events import EventBus
from .models import (
    Decision,
    HumanDecision,
    LoanApplication,
    LoanApplicationCreate,
    LoanStatus,
    Recommendation,
    WorkflowEvent,
    utcnow,
)
from .store import Store

ALLOWED_TRANSITIONS: dict[LoanStatus, set[LoanStatus]] = {
    LoanStatus.SUBMITTED: {LoanStatus.UNDER_REVIEW},
    LoanStatus.UNDER_REVIEW: {LoanStatus.PENDING_APPROVAL, LoanStatus.NEEDS_INFO},
    LoanStatus.NEEDS_INFO: {LoanStatus.UNDER_REVIEW},
    LoanStatus.PENDING_APPROVAL: {LoanStatus.APPROVED, LoanStatus.REJECTED, LoanStatus.NEEDS_INFO},
    LoanStatus.APPROVED: set(),
    LoanStatus.REJECTED: set(),
}

# Loans at or above this amount always need a human decision, whatever the agent says.
HUMAN_REVIEW_THRESHOLD = 50_000


class InvalidTransition(Exception):
    pass


class NotFound(Exception):
    pass


class LoanWorkflow:
    def __init__(self, store: Store, bus: EventBus) -> None:
        self.store = store
        self.bus = bus

    def _emit(self, app: LoanApplication, type_: str, actor: str, **data) -> None:
        self.bus.publish(WorkflowEvent(application_id=app.id, type=type_, actor=actor, data=data))

    def get(self, app_id: str) -> LoanApplication:
        app = self.store.get_application(app_id)
        if app is None:
            raise NotFound(app_id)
        return app

    def transition(self, app: LoanApplication, to: LoanStatus, actor: str, **data) -> LoanApplication:
        if to not in ALLOWED_TRANSITIONS[app.status]:
            raise InvalidTransition(f"{app.status.value} -> {to.value} is not allowed")
        previous = app.status
        app.status = to
        app.updated_at = utcnow()
        self.store.save_application(app)
        self._emit(app, "status_changed", actor, **{"from": previous.value, "to": to.value}, **data)
        return app

    def submit(self, payload: LoanApplicationCreate) -> LoanApplication:
        app = LoanApplication(**payload.model_dump())
        self.store.save_application(app)
        self._emit(app, "application_submitted", "applicant", amount=app.loan_amount)
        return app

    def start_review(self, app_id: str) -> LoanApplication:
        app = self.get(app_id)
        return self.transition(app, LoanStatus.UNDER_REVIEW, "system")

    def apply_recommendation(self, app_id: str, rec: Recommendation) -> LoanApplication:
        """Record the agent's recommendation. The agent can request more info, but it
        can never approve or reject on its own: those always go to PENDING_APPROVAL."""
        app = self.get(app_id)
        if app.loan_amount >= HUMAN_REVIEW_THRESHOLD:
            rec.requires_human = True
        app.recommendation = rec
        self._emit(
            app,
            "agent_recommendation",
            "review-agent",
            decision=rec.decision.value,
            confidence=rec.confidence,
            reasons=rec.reasons,
        )
        target = LoanStatus.NEEDS_INFO if rec.decision == Decision.NEEDS_INFO else LoanStatus.PENDING_APPROVAL
        return self.transition(app, target, "review-agent")

    def human_decision(self, app_id: str, decision: HumanDecision) -> LoanApplication:
        app = self.get(app_id)
        target = {
            Decision.APPROVE: LoanStatus.APPROVED,
            Decision.REJECT: LoanStatus.REJECTED,
            Decision.NEEDS_INFO: LoanStatus.NEEDS_INFO,
        }[decision.decision]
        if app.status != LoanStatus.PENDING_APPROVAL:
            raise InvalidTransition(f"Cannot decide on an application in {app.status.value}")
        app.decided_by = decision.reviewer
        return self.transition(app, target, decision.reviewer, note=decision.note)

    def add_documents(self, app_id: str, documents: list[str]) -> LoanApplication:
        app = self.get(app_id)
        app.documents = sorted(set(app.documents) | set(documents))
        self.store.save_application(app)
        self._emit(app, "documents_added", "applicant", documents=documents)
        if app.status == LoanStatus.NEEDS_INFO:
            app = self.transition(app, LoanStatus.UNDER_REVIEW, "system")
        return app
