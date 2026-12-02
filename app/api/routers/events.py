"""Server-Sent Events: live alert and roster updates for staff dashboards."""
from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.api.deps import get_services, staff_only
from app.api.schemas import AlertOut, StaffOut
from app.container import Services
from app.orchestration.events import DomainEvent

router = APIRouter(tags=["staff alerts"])

HEARTBEAT_SECONDS = 15.0


def format_sse(event: DomainEvent) -> str:
    if event.type == "alert":
        data = AlertOut.from_domain(event.payload).model_dump(mode="json")
    elif event.type == "staff":
        data = StaffOut.from_domain(event.payload).model_dump(mode="json")
    else:
        data = {}
    return f"event: {event.type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/events", dependencies=[Depends(staff_only)],
            summary="Live updates (text/event-stream): alert, staff, resync")
async def events(request: Request, svc: Services = Depends(get_services)) -> StreamingResponse:
    queue = svc.bus.subscribe()

    async def stream() -> AsyncIterator[str]:
        try:
            yield "retry: 3000\nevent: ready\ndata: {}\n\n"
            while not await request.is_disconnected():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_SECONDS)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield format_sse(event)
        finally:
            svc.bus.unsubscribe(queue)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
