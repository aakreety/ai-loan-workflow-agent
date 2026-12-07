# LoanFlow AI

[![CI](https://github.com/aakreety/ai-loan-workflow-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/aakreety/ai-loan-workflow-agent/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-009688)
![React](https://img.shields.io/badge/React-TypeScript-61DAFB)

An AI-assisted loan review workflow with **human-in-the-loop approval**.
A tool-calling review agent checks documents, affordability and lending policy,
then recommends a decision. The final approval or rejection is always made by a person,
and every step is recorded in an event-based audit trail.

![Dashboard](docs/dashboard.png)

## Why this project

Loan operations teams spend a lot of time on repetitive checks: missing documents,
debt-to-income math, policy thresholds. This project automates those checks with an
AI agent while keeping humans in control of the decision. It is modeled on the
loan origination workflows I worked on in fintech.

## Features

- **Workflow state machine**: `SUBMITTED → UNDER_REVIEW → PENDING_APPROVAL → APPROVED / REJECTED`, with a `NEEDS_INFO` loop. Invalid transitions are rejected.
- **Event-driven audit trail**: every action publishes an event that is persisted and fanned out to subscribers.
- **AI review agent with tool calling**: the agent calls deterministic tools (`check_documents`, `calculate_dti`, `lookup_policy`) and returns a structured, validated recommendation.
- **Pluggable reasoning provider**: any OpenAI-compatible LLM, or a deterministic rule-based provider (default; no API key needed).
- **Guardrails**:
  - the agent can only recommend; it never approves or rejects on its own
  - an approval is overridden to `NEEDS_INFO` if required documents are missing
  - low-confidence results and loans of $50k+ are flagged for human review
  - if the LLM fails (API error or invalid JSON), the agent falls back to the rule-based provider
- **REST API** (FastAPI) with OpenAPI docs at `/docs`.
- **React + TypeScript dashboard**: review queue, agent reasoning, approve/reject actions, audit timeline.
- **CI/CD**: GitHub Actions runs lint, tests, the frontend build and the Docker build.

## Architecture

```mermaid
flowchart LR
    UI[React + TS dashboard] -->|REST| API[FastAPI]
    API --> WF[Workflow state machine]
    API --> AG[Review agent]
    AG -->|tool calls| T[Tools: documents, DTI, policy]
    AG --> P{Provider}
    P --> LLM[OpenAI-compatible LLM]
    P --> RB[Rule-based fallback]
    WF --> BUS[Event bus]
    BUS --> DB[(SQLite: applications + audit events)]
    BUS --> SUB[Subscribers: logging / notifications]
```

## Tech stack

| Layer | Tech |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLite |
| AI | OpenAI-compatible Chat Completions with tool calling |
| Frontend | React 18, TypeScript, Vite |
| DevOps | Docker, Docker Compose, GitHub Actions |
| Quality | pytest (15 tests, including a mocked LLM tool loop), Ruff |

## Run it

**With Docker**

```bash
docker compose up --build
# Dashboard: http://localhost:8080   API docs: http://localhost:8000/docs
```

**Locally**

```bash
# Backend
cd backend
pip install -r requirements-dev.txt
uvicorn app.main:app --reload          # http://localhost:8000/docs

# Frontend (in a second terminal)
cd frontend
npm install
npm run dev                            # http://localhost:5173
```

**Use an LLM instead of the rule-based provider**

```bash
export LLM_PROVIDER=openai
export OPENAI_API_KEY=sk-...
export LLM_MODEL=gpt-4o-mini           # optional
# OPENAI_BASE_URL works for any OpenAI-compatible endpoint
```

## API

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/applications` | Submit an application |
| `GET` | `/applications?status=` | List applications, optionally filtered by status |
| `GET` | `/applications/{id}` | Get one application |
| `POST` | `/applications/{id}/review` | Run the AI review agent |
| `POST` | `/applications/{id}/documents` | Add documents (re-opens review when info was requested) |
| `POST` | `/applications/{id}/decision` | Human decision: `APPROVE`, `REJECT` or `NEEDS_INFO` |
| `GET` | `/applications/{id}/events` | Audit trail |

## Tests

```bash
cd backend && pytest -q
```

The tests cover the amortization and DTI math, policy decisions, the guardrails,
fallback on provider failure, the full LLM tool-calling loop (with a mocked HTTP
transport), and the end-to-end API workflow.

## Project structure

```
backend/
  app/
    agent/        # review agent, tools, LLM + rule-based providers
    workflow.py   # state machine and transitions
    events.py     # event bus
    store.py      # SQLite persistence
    main.py       # FastAPI routes
  tests/
frontend/
  src/            # React + TypeScript dashboard
.github/workflows/ci.yml
docker-compose.yml
```
