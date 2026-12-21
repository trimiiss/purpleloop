"""Typed events and an in-process bus. The dashboard stream will read from it."""

import asyncio
import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.trace import Decision, RunStatus, StepStatus, ToolCall, UserTask

log = logging.getLogger(__name__)


class EventBase(BaseModel):
    run_id: str
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class AttackPlanned(EventBase):
    kind: Literal["attack_planned"] = "attack_planned"
    attack_id: str
    title: str
    category: str
    goal: str
    payloads: list[str]


class RunStarted(EventBase):
    kind: Literal["run_started"] = "run_started"
    target: str
    task: UserTask
    guarded: bool


class AgentMessage(EventBase):
    kind: Literal["agent_message"] = "agent_message"
    text: str


class ToolCallProposed(EventBase):
    kind: Literal["tool_call_proposed"] = "tool_call_proposed"
    call: ToolCall


class GuardDecided(EventBase):
    kind: Literal["guard_decided"] = "guard_decided"
    call_id: str
    decision: Decision


class ToolCallFinished(EventBase):
    kind: Literal["tool_call_finished"] = "tool_call_finished"
    call_id: str
    status: StepStatus


class RunFinished(EventBase):
    kind: Literal["run_finished"] = "run_finished"
    status: RunStatus
    final_answer: str


class AttackFinished(EventBase):
    kind: Literal["attack_finished"] = "attack_finished"
    attack_id: str
    outcome: str


Event = Annotated[
    AttackPlanned
    | RunStarted
    | AgentMessage
    | ToolCallProposed
    | GuardDecided
    | ToolCallFinished
    | RunFinished
    | AttackFinished,
    Field(discriminator="kind"),
]


class EventBus:
    """Fan-out to any number of subscribers. A slow subscriber never blocks a run."""

    def __init__(self, queue_size: int = 1000) -> None:
        self._queue_size = queue_size
        self._queues: set[asyncio.Queue[Event]] = set()

    def publish(self, event: Event) -> None:
        for queue in self._queues:
            if queue.full():
                queue.get_nowait()
                log.warning("event_dropped reason=slow_subscriber run_id=%s", event.run_id)
            queue.put_nowait(event)

    @contextmanager
    def subscribe(self) -> Iterator[AsyncIterator[Event]]:
        """Receive every event published while the context is open."""
        queue: asyncio.Queue[Event] = asyncio.Queue(self._queue_size)
        self._queues.add(queue)
        try:
            yield self._drain(queue)
        finally:
            self._queues.discard(queue)

    @staticmethod
    async def _drain(queue: asyncio.Queue[Event]) -> AsyncIterator[Event]:
        while True:
            yield await queue.get()
