"""手动命令接口。"""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status

from lacopro.agent.events import AgentEvent, EventPriority, EventQueue, EventType

from ..schemas.commands import ManualCommandIn, ManualCommandOut

router = APIRouter(tags=["commands"])


async def get_event_queue(request: Request) -> EventQueue:
    queue = getattr(request.app.state, "event_queue", None)
    if queue is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="event queue not configured")
    return queue


def _build_payload(data: ManualCommandIn) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"command": data.command}
    payload.update(data.parameters)
    return payload


@router.post("/commands/manual", response_model=ManualCommandOut, status_code=status.HTTP_202_ACCEPTED)
async def enqueue_manual_command(
    data: ManualCommandIn,
    queue: EventQueue = Depends(get_event_queue),
) -> ManualCommandOut:
    priority: Optional[EventPriority] = data.priority
    payload = _build_payload(data)
    event = AgentEvent.create(
        EventType.MANUAL_COMMAND,
        source=data.source,
        payload=payload,
        priority=priority,
    )
    await queue.put(event)
    return ManualCommandOut(
        event_id=event.event_id,
        priority=int(event.priority),
        queued=True,
    )


__all__ = ["router"]
