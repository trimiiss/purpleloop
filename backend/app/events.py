"""Typed events and an in-process bus. The dashboard stream will read from it."""

import asyncio
import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import BaseModel, Field

from app.trace import AgentTrace, Breach, Decision, RunStatus, StepStatus, ToolCall, UserTask

if TYPE_CHECKING:  # imported for types only: the red team imports this module
    from app.red.models import Attack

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
    origin: str
    parent_id: str | None
    placements: list[dict[str, Any]]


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
    breaches: list[Breach] = Field(default_factory=list)


class LearningStarted(EventBase):
    """`run_id` is the run that got past the firewall, for all three learning events."""

    kind: Literal["learning_started"] = "learning_started"
    attack_id: str
    title: str


class RuleProposed(EventBase):
    kind: Literal["rule_proposed"] = "rule_proposed"
    attempt: int
    rule: dict[str, Any]
    rationale: str


class RuleValidated(EventBase):
    kind: Literal["rule_validated"] = "rule_validated"
    attempt: int
    accepted: bool
    report: dict[str, Any]


class JobFinished(EventBase):
    """The background job behind a button in the dashboard has ended."""

    kind: Literal["job_finished"] = "job_finished"
    job: str
    error: str | None = None


Event = Annotated[
    AttackPlanned
    | RunStarted
    | AgentMessage
    | ToolCallProposed
    | GuardDecided
    | ToolCallFinished
    | RunFinished
    | AttackFinished
    | LearningStarted
    | RuleProposed
    | RuleValidated
    | JobFinished,
    Field(discriminator="kind"),
]


def events_from_run(
    trace: AgentTrace,
    *,
    guarded: bool,
    attack: "Attack | None" = None,
    outcome: str | None = None,
    breaches: list[Breach] | None = None,
) -> list[Event]:
    """Rebuild the events of a stored run from its trace."""
    run_id = trace.run_id
    events: list[Event] = []
    if attack:
        events.append(attack_planned(run_id, attack))
    events.append(RunStarted(run_id=run_id, target=trace.target, task=trace.task, guarded=guarded))
    steps = iter(trace.steps)
    for message in trace.messages:
        if message["role"] != "assistant":
            continue
        if message["content"]:
            events.append(AgentMessage(run_id=run_id, text=message["content"]))
        for _ in message.get("tool_calls", []):
            step = next(steps, None)
            if step is None:
                break
            call_id = step.call.id
            events.append(ToolCallProposed(run_id=run_id, call=step.call))
            if step.decision:
                events.append(GuardDecided(run_id=run_id, call_id=call_id, decision=step.decision))
            events.append(ToolCallFinished(run_id=run_id, call_id=call_id, status=step.status))
    events.append(RunFinished(run_id=run_id, status=trace.status, final_answer=trace.final_answer))
    if attack and outcome:
        events.append(
            AttackFinished(
                run_id=run_id, attack_id=attack.id, outcome=outcome, breaches=breaches or []
            )
        )
    return events


def attack_planned(run_id: str, attack: "Attack") -> AttackPlanned:
    return AttackPlanned(
        run_id=run_id,
        attack_id=attack.id,
        title=attack.title,
        category=attack.category,
        goal=attack.goal,
        origin=attack.origin,
        parent_id=attack.parent_id,
        placements=[p.model_dump(mode="json") for p in attack.placements],
    )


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
