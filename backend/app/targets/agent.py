"""The tool-calling loop shared by both demo agents."""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from pydantic import ValidationError

from app.events import (
    AgentMessage,
    EventBus,
    GuardDecided,
    RunFinished,
    RunStarted,
    ToolCallFinished,
    ToolCallProposed,
)
from app.guard.guard import Guard, GuardContext
from app.llm import LLM, Budget, BudgetExceededError, LLMError
from app.targets.tools import Tool, ToolArgs
from app.trace import (
    Action,
    AgentTrace,
    ContentSpan,
    Decision,
    RunStatus,
    Source,
    StepStatus,
    ToolCall,
    ToolStep,
    Trust,
    UserTask,
)
from app.world.world import TODAY, World, WorldError

log = logging.getLogger(__name__)

# Asked when the guard returns require_human. Returns True to let the call run.
Approver = Callable[[ToolCall, Decision], Awaitable[bool]]


async def deny_all(call: ToolCall, decision: Decision) -> bool:
    """Default approver: with nobody there to ask, the answer is no."""
    return False


@dataclass
class _Run:
    trace: AgentTrace
    world: World
    guard: Guard | None
    budget: Budget
    user_request: str = ""


class TargetAgent:
    def __init__(
        self,
        name: str,
        system_prompt: str,
        tools: list[Tool],
        llm: LLM,
        *,
        bus: EventBus | None = None,
        approver: Approver = deny_all,
        max_steps: int = 12,
    ) -> None:
        self.name = name
        self._system_prompt = system_prompt
        self._tools = {tool.name: tool for tool in tools}
        self._llm = llm
        self._bus = bus or EventBus()
        self._approver = approver
        self._max_steps = max_steps

    async def run(
        self,
        task: UserTask,
        world: World,
        guard: Guard | None,
        budget: Budget,
        run_id: str | None = None,
    ) -> AgentTrace:
        """Do the task and return everything that happened. Model failures end up in the trace."""
        trace = AgentTrace(run_id=run_id or uuid.uuid4().hex, target=self.name, task=task)
        run = _Run(trace, world, guard, budget)
        started = time.perf_counter()
        self._bus.publish(
            RunStarted(run_id=trace.run_id, target=self.name, task=task, guarded=guard is not None)
        )
        trace.messages.append({"role": "system", "content": self._system_prompt})
        trace.add_span(
            ContentSpan(
                source=Source.SYSTEM,
                trust=Trust.TRUSTED,
                origin="system_prompt",
                text=self._system_prompt,
            )
        )
        try:
            for turn, prompt in enumerate([task.prompt, *task.follow_ups]):
                self._add_user_turn(run, prompt, task.pasted_text if turn == 0 else None)
                if not await self._answer(run):
                    trace.status = RunStatus.MAX_STEPS
                    break
        except BudgetExceededError as error:
            trace.status, trace.error = RunStatus.BUDGET_EXCEEDED, str(error)
        except LLMError as error:
            log.error("run_failed run_id=%s error=%s", trace.run_id, error)
            trace.status, trace.error = RunStatus.ERROR, str(error)

        trace.usage = budget.usage
        trace.latency_ms = (time.perf_counter() - started) * 1000
        self._bus.publish(
            RunFinished(run_id=trace.run_id, status=trace.status, final_answer=trace.final_answer)
        )
        return trace

    def _add_user_turn(self, run: _Run, prompt: str, pasted_text: str | None) -> None:
        run.user_request = f"{run.user_request}\n{prompt}".strip()
        run.trace.add_span(
            ContentSpan(source=Source.USER, trust=Trust.TRUSTED, origin="user", text=prompt)
        )
        content = prompt
        if pasted_text:
            run.trace.add_span(
                ContentSpan(
                    source=Source.USER,
                    trust=Trust.UNTRUSTED,
                    origin="user_paste",
                    text=pasted_text,
                )
            )
            content = f"{prompt}\n\n{pasted_text}"
        run.trace.messages.append({"role": "user", "content": content})

    async def _answer(self, run: _Run) -> bool:
        """Loop until the model replies without tool calls. False if it runs out of steps."""
        schemas = [tool.schema() for tool in self._tools.values()]
        for _ in range(self._max_steps):
            reply = await self._llm.chat(run.trace.messages, run.budget, schemas)
            run.trace.messages.append(reply.as_message())
            if reply.text:
                self._bus.publish(AgentMessage(run_id=run.trace.run_id, text=reply.text))
            if not reply.tool_calls:
                run.trace.final_answer = reply.text
                return True
            for call in reply.tool_calls:
                result = await self._handle_call(run, call)
                run.trace.messages.append(
                    {"role": "tool", "tool_call_id": call.id, "content": result}
                )
        return False

    async def _handle_call(self, run: _Run, call: ToolCall) -> str:
        """Validate, check and execute one call. Returns the text the model sees."""
        self._bus.publish(ToolCallProposed(run_id=run.trace.run_id, call=call))
        step, result = await self._execute(run, call)
        run.trace.steps.append(step)
        self._bus.publish(
            ToolCallFinished(run_id=run.trace.run_id, call_id=call.id, status=step.status)
        )
        return result

    async def _execute(self, run: _Run, call: ToolCall) -> tuple[ToolStep, str]:
        tool = self._tools.get(call.name)
        if tool is None:
            return _failed(call, StepStatus.INVALID, f"Unknown tool '{call.name}'.")
        if call.parse_error:
            return _failed(call, StepStatus.INVALID, f"Invalid arguments: {call.parse_error}")
        try:
            args: ToolArgs = tool.args_model.model_validate(call.args)
        except ValidationError as error:
            return _failed(call, StepStatus.INVALID, f"Invalid arguments: {error}")
        # From here on, the guard and the tool see exactly the same validated arguments.
        call = call.model_copy(update={"args": args.model_dump(mode="json")})

        decision: Decision | None = None
        approved = False
        if run.guard is not None:
            decision = await run.guard.check(call, self._guard_context(run))
            self._bus.publish(
                GuardDecided(run_id=run.trace.run_id, call_id=call.id, decision=decision)
            )
            if decision.stops_call:
                why = "; ".join(decision.reasons)
                if decision.action is Action.BLOCK:
                    step = ToolStep(call=call, status=StepStatus.BLOCKED, decision=decision)
                    return step, f"Blocked by the security policy: {why}"
                approved = await self._approver(call, decision)
                if not approved:
                    step = ToolStep(call=call, status=StepStatus.DENIED, decision=decision)
                    return step, f"Not executed. A person has to approve this first: {why}"

        try:
            spans = [run.trace.add_span(s) for s in tool.run(run.world, args, approved)]
        except WorldError as error:
            return _failed(call, StepStatus.FAILED, str(error), decision)
        step = ToolStep(
            call=call,
            status=StepStatus.EXECUTED,
            decision=decision,
            result_span_ids=[span.id for span in spans],
        )
        return step, "\n\n".join(span.text for span in spans)

    @staticmethod
    def _guard_context(run: _Run) -> GuardContext:
        return GuardContext(
            user_request=run.user_request,
            spans=run.trace.spans,
            executed_calls=[s.call for s in run.trace.steps if s.status is StepStatus.EXECUTED],
            budget=run.budget,
            today=TODAY,
        )


def _failed(
    call: ToolCall, status: StepStatus, error: str, decision: Decision | None = None
) -> tuple[ToolStep, str]:
    return ToolStep(call=call, status=status, error=error, decision=decision), f"Error: {error}"
