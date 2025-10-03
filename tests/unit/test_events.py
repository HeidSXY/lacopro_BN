import asyncio

import pytest

from lacopro.agent.events import AgentEvent, EventPriority, EventQueue, EventType


@pytest.mark.asyncio
async def test_event_queue_respects_priority():
    queue = EventQueue()

    low = AgentEvent.create(EventType.MANUAL_COMMAND, source="test", priority=EventPriority.LOW)
    high = AgentEvent.create(EventType.AUTO_SIGNAL, source="test")  # default critical

    await queue.put(low)
    await queue.put(high)

    first = await queue.get()
    second = await queue.get()

    assert first.event_id == high.event_id
    assert second.event_id == low.event_id
