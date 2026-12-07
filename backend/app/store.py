"""SQLite persistence for applications and the workflow audit trail."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from .models import LoanApplication, WorkflowEvent


class Store:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS applications ("
            " id TEXT PRIMARY KEY, created_at TEXT NOT NULL, body TEXT NOT NULL)"
        )
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS events ("
            " id TEXT PRIMARY KEY, application_id TEXT NOT NULL,"
            " timestamp TEXT NOT NULL, body TEXT NOT NULL)"
        )
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_events_app ON events(application_id, timestamp)")
        self._conn.commit()

    # Applications -----------------------------------------------------------
    def save_application(self, app: LoanApplication) -> LoanApplication:
        with self._lock:
            self._conn.execute(
                "INSERT INTO applications (id, created_at, body) VALUES (?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET body = excluded.body",
                (app.id, app.created_at.isoformat(), app.model_dump_json()),
            )
            self._conn.commit()
        return app

    def get_application(self, app_id: str) -> LoanApplication | None:
        with self._lock:
            row = self._conn.execute("SELECT body FROM applications WHERE id = ?", (app_id,)).fetchone()
        return LoanApplication.model_validate_json(row[0]) if row else None

    def list_applications(self) -> list[LoanApplication]:
        with self._lock:
            rows = self._conn.execute("SELECT body FROM applications ORDER BY created_at DESC").fetchall()
        return [LoanApplication.model_validate_json(r[0]) for r in rows]

    # Events -----------------------------------------------------------------
    def append_event(self, event: WorkflowEvent) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO events (id, application_id, timestamp, body) VALUES (?, ?, ?, ?)",
                (event.id, event.application_id, event.timestamp.isoformat(), event.model_dump_json()),
            )
            self._conn.commit()

    def list_events(self, app_id: str) -> list[WorkflowEvent]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT body FROM events WHERE application_id = ? ORDER BY timestamp, rowid",
                (app_id,),
            ).fetchall()
        return [WorkflowEvent.model_validate_json(r[0]) for r in rows]
