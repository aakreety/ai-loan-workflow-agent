import pytest
from fastapi.testclient import TestClient

from app.agent import ReviewAgent, RuleBasedProvider
from app.main import create_app

GOOD = dict(
    applicant_name="Ana Lee",
    loan_amount=15_000,
    term_months=36,
    annual_income=80_000,
    monthly_debt=300,
    credit_score=760,
    documents=["id_proof", "income_proof"],
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(db_path=":memory:", agent=ReviewAgent(RuleBasedProvider()), seed=False))


def test_full_happy_path(client):
    app_id = client.post("/applications", json=GOOD).json()["id"]

    reviewed = client.post(f"/applications/{app_id}/review").json()
    assert reviewed["status"] == "PENDING_APPROVAL"
    assert reviewed["recommendation"]["decision"] == "APPROVE"

    decided = client.post(f"/applications/{app_id}/decision", json={"decision": "APPROVE", "reviewer": "akriti"}).json()
    assert decided["status"] == "APPROVED"
    assert decided["decided_by"] == "akriti"

    types = [e["type"] for e in client.get(f"/applications/{app_id}/events").json()]
    assert types[0] == "application_submitted"
    assert "agent_recommendation" in types
    assert types.count("status_changed") == 3


def test_missing_documents_loop(client):
    app_id = client.post("/applications", json={**GOOD, "documents": ["id_proof"]}).json()["id"]
    assert client.post(f"/applications/{app_id}/review").json()["status"] == "NEEDS_INFO"

    after_upload = client.post(f"/applications/{app_id}/documents", json={"documents": ["income_proof"]}).json()
    assert after_upload["status"] == "UNDER_REVIEW"
    assert client.post(f"/applications/{app_id}/review").json()["status"] == "PENDING_APPROVAL"


def test_cannot_decide_before_review(client):
    app_id = client.post("/applications", json=GOOD).json()["id"]
    resp = client.post(f"/applications/{app_id}/decision", json={"decision": "APPROVE", "reviewer": "x"})
    assert resp.status_code == 409


def test_large_loans_always_require_human(client):
    big = {
        **GOOD,
        "loan_amount": 60_000,
        "annual_income": 250_000,
        "documents": ["id_proof", "income_proof", "bank_statements", "tax_returns"],
    }
    app_id = client.post("/applications", json=big).json()["id"]
    rec = client.post(f"/applications/{app_id}/review").json()["recommendation"]
    assert rec["requires_human"] is True


def test_validation_and_not_found(client):
    assert client.post("/applications", json={**GOOD, "credit_score": 900}).status_code == 422
    assert client.get("/applications/does-not-exist").status_code == 404


def test_filter_by_status(client):
    client.post("/applications", json=GOOD)
    assert len(client.get("/applications", params={"status": "SUBMITTED"}).json()) == 1
    assert client.get("/applications", params={"status": "APPROVED"}).json() == []
