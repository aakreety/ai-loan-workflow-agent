"""In-process event bus. Every event is persisted as an audit record, then fanned
out to subscribers (e.g. notifications, metrics, downstream integrations)."""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable

from .models import WorkflowEvent
from .store import Store

log = logging.getLogger(__name__)
Handler = Callable[[WorkflowEvent], None]


class EventBus:
    def __init__(self, store: Store) -> None:
        self._store = store
        self._subscribers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, event_type: str, handler: Handler) -> None:
        """Subscribe to one event type, or "*" for all events."""
        self._subscribers[event_type].append(handler)

    def publish(self, event: WorkflowEvent) -> None:
        self._store.append_event(event)
        for handler in self._subscribers[event.type] + self._subscribers["*"]:
            try:
                handler(event)
            except Exception:  # a failing subscriber must not break the workflow
                log.exception("Subscriber failed for event %s", event.type)
