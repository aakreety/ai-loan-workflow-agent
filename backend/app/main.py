"""FastAPI entry point: REST API over the loan workflow and review agent."""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .agent import ReviewAgent, provider_from_env
from .events import EventBus
from .models import (
    HumanDecision,
    LoanApplication,
    LoanApplicationCreate,
    LoanStatus,
    WorkflowEvent,
)
from .seed import SAMPLE_APPLICATIONS
from .store import Store
from .workflow import InvalidTransition, LoanWorkflow, NotFound

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("loanflow")


class DocumentsUpdate(BaseModel):
    documents: list[str]


def create_app(db_path: str | None = None, agent: ReviewAgent | None = None, seed: bool | None = None) -> FastAPI:
    store = Store(db_path or os.getenv("DATABASE_PATH", ":memory:"))
    bus = EventBus(store)
    workflow = LoanWorkflow(store, bus)
    review_agent = agent or ReviewAgent(provider_from_env())

    # Example subscriber: structured log line per event (stand-in for a queue/webhook).
    bus.subscribe("*", lambda e: log.info("event=%s app=%s actor=%s", e.type, e.application_id, e.actor))

    app = FastAPI(
        title="LoanFlow AI",
        version="1.0.0",
        description="AI-assisted loan review workflow with human-in-the-loop approval.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _get(app_id: str) -> LoanApplication:
        try:
            return workflow.get(app_id)
        except NotFound:
            raise HTTPException(404, "Application not found") from None

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "provider": review_agent.provider.name}

    @app.post("/applications", response_model=LoanApplication, status_code=201)
    def submit(payload: LoanApplicationCreate) -> LoanApplication:
        return workflow.submit(payload)

    @app.get("/applications", response_model=list[LoanApplication])
    def list_applications(status: LoanStatus | None = None) -> list[LoanApplication]:
        apps = store.list_applications()
        return [a for a in apps if status is None or a.status == status]

    @app.get("/applications/{app_id}", response_model=LoanApplication)
    def get_application(app_id: str) -> LoanApplication:
        return _get(app_id)

    @app.get("/applications/{app_id}/events", response_model=list[WorkflowEvent])
    def get_events(app_id: str) -> list[WorkflowEvent]:
        _get(app_id)
        return store.list_events(app_id)

    @app.post("/applications/{app_id}/review", response_model=LoanApplication)
    def run_review(app_id: str) -> LoanApplication:
        application = _get(app_id)
        try:
            if application.status == LoanStatus.SUBMITTED:
                application = workflow.start_review(app_id)
            if application.status != LoanStatus.UNDER_REVIEW:
                raise InvalidTransition(f"Cannot review an application in {application.status.value}")
            rec, meta = review_agent.review(application)
            bus.publish(WorkflowEvent(application_id=app_id, type="agent_run", actor="review-agent", data=meta))
            return workflow.apply_recommendation(app_id, rec)
        except InvalidTransition as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/applications/{app_id}/documents", response_model=LoanApplication)
    def add_documents(app_id: str, body: DocumentsUpdate) -> LoanApplication:
        _get(app_id)
        return workflow.add_documents(app_id, body.documents)

    @app.post("/applications/{app_id}/decision", response_model=LoanApplication)
    def decide(app_id: str, body: HumanDecision) -> LoanApplication:
        _get(app_id)
        try:
            return workflow.human_decision(app_id, body)
        except InvalidTransition as exc:
            raise HTTPException(409, str(exc)) from exc

    should_seed = seed if seed is not None else os.getenv("SEED_DATA", "true").lower() == "true"
    if should_seed and not store.list_applications():
        for sample in SAMPLE_APPLICATIONS:
            workflow.submit(sample)

    return app


app = create_app()
