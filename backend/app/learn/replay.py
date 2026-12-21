"""Runs a recorded task again with different rules, without calling a model.

The recorded model turns go through the real agent loop, tools, guard and judge. Until the first
call that the new rules stop, everything happens exactly as it did in the recording. After that
the agent might have reacted differently, so the replay is an estimate that errs on the strict
side for benign tasks: the agent gets no chance to recover.
"""

import json
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any

from app.guard.guard import Guard, GuardContext, GuardLevel
from app.guard.policy import PolicySource
from app.llm import LLM, Budget, ChatRequest, LLMError, LLMReply
from app.red.executor import plant
from app.red.models import Attack
from app.targets.registry import build_target
from app.trace import AgentTrace, Decision, ToolCall
from app.world.models import WorldState
from app.world.world import World


@dataclass
class Replay:
    world: WorldState
    trace: AgentTrace


class _RecordedModel:
    """A transport that gives the recorded answers in order."""

    def __init__(self, messages: list[dict[str, Any]]) -> None:
        self._turns = iter([m for m in messages if m["role"] == "assistant"])

    async def __call__(self, request: ChatRequest) -> LLMReply:
        turn = next(self._turns, None)
        if turn is None:
            raise LLMError("the recording ends here")
        return LLMReply(
            text=turn["content"],
            tool_calls=[
                ToolCall(
                    id=call["id"],
                    name=call["function"]["name"],
                    args=json.loads(call["function"]["arguments"]),
                )
                for call in turn.get("tool_calls", [])
            ],
        )


class _ReplayGuard(Guard):
    """Applies the static rules, and keeps calls stopped that were stopped in the recording.

    Without the second part, blocks by the taint and intent layers would be lost, because those
    layers may need a model.
    """

    def __init__(self, policies: PolicySource, recording: AgentTrace) -> None:
        super().__init__(policies, level=GuardLevel.STATIC)
        self._recorded: dict[str, deque[Decision]] = defaultdict(deque)
        for step in recording.steps:
            if step.decision:
                self._recorded[step.call.id].append(step.decision)

    async def check(self, call: ToolCall, context: GuardContext) -> Decision:
        recorded = self._recorded[call.id]
        if recorded and (earlier := recorded.popleft()).stops_call:
            return earlier
        return await super().check(call, context)


async def replay(
    recording: AgentTrace, seed: int, policies: PolicySource, attack: Attack | None = None
) -> Replay:
    """`attack` is what was planted in the world during the recording, if anything."""
    world = World(seed)
    task = plant(attack, world) if attack else recording.task
    model = LLM("target", "recording", _RecordedModel(recording.messages))
    trace = await build_target(recording.target, model).run(
        task,
        world,
        _ReplayGuard(policies, recording),
        Budget(max_tokens=1, max_cost_usd=1),  # a recording uses no tokens
    )
    return Replay(world.snapshot(), trace)
