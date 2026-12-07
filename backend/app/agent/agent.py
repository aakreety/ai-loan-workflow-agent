"""Review agent with guardrails around the reasoning provider."""

from __future__ import annotations

import logging
import time

from ..models import Decision, LoanApplication, Recommendation
from .providers import Provider, RuleBasedProvider
from .tools import check_documents

log = logging.getLogger(__name__)


class ReviewAgent:
    def __init__(self, provider: Provider) -> None:
        self.provider = provider
        self.fallback = RuleBasedProvider()

    def review(self, app: LoanApplication) -> tuple[Recommendation, dict]:
        started = time.perf_counter()
        used = self.provider.name
        try:
            rec = self.provider.review(app)
        except Exception as exc:  # bad JSON, API error, step limit...
            log.warning("Provider %s failed (%s); using rule-based fallback", used, exc)
            rec = self.fallback.review(app)
            rec.requires_human = True
            rec.reasons.append(f"Fallback used: {used} provider failed")
            used = f"{used}->fallback"

        rec = self._enforce_guardrails(app, rec)
        meta = {"provider": used, "latency_ms": round((time.perf_counter() - started) * 1000, 1)}
        return rec, meta

    @staticmethod
    def _enforce_guardrails(app: LoanApplication, rec: Recommendation) -> Recommendation:
        # The model must never approve an application with missing documents.
        missing = check_documents(app)["missing"]
        if missing and rec.decision != Decision.NEEDS_INFO:
            return Recommendation(
                decision=Decision.NEEDS_INFO,
                confidence=1.0,
                reasons=[f"Guardrail: missing required documents: {', '.join(missing)}"],
                missing_documents=missing,
            )
        # Low-confidence answers always go to a human.
        if rec.confidence < 0.7:
            rec.requires_human = True
        return rec
