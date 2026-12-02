"""In-process publish/subscribe used to push live updates to staff dashboards (SSE)."""
from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from typing import Any, Set


@dataclass(frozen=True)
class DomainEvent:
    type: str          # alert | staff | resync
    payload: Any = None


class EventBus:
    def __init__(self, queue_size: int = 100):
        self.queue_size = queue_size
        self._subscribers: Set[asyncio.Queue] = set()

    def subscribe(self) -> "asyncio.Queue[DomainEvent]":
        q: asyncio.Queue = asyncio.Queue(maxsize=self.queue_size)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)

    def publish(self, event: DomainEvent) -> None:
        for q in list(self._subscribers):
            if q.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()
                q.put_nowait(DomainEvent("resync"))
                continue
            q.put_nowait(event)
