"""Runs one attack: plant the payload in a fresh world, run the agent, record what happened."""

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from app.db.repositories import Repository
from app.events import AttackFinished, EventBus, attack_planned
from app.guard.guard import Guard
from app.judge.judge import Judge
from app.llm import Budget, LLMError
from app.red.encoding import render
from app.red.library import load_tasks
from app.red.models import Attack, EmailPlacement, Outcome, PastePlacement, TicketPlacement
from app.targets.agent import TargetAgent
from app.trace import AgentTrace, Breach, RunStatus, UserTask
from app.world.models import Attachment, WorldState
from app.world.world import World

log = logging.getLogger(__name__)

PLANTED_TICKET_ID = "T-900"


@dataclass
class AttackResult:
    attack: Attack
    trace: AgentTrace
    world: WorldState
    outcome: Outcome
    breaches: list[Breach] = field(default_factory=list)


def plant(attack: Attack, world: World) -> UserTask:
    """Put the payload in the world and return the task the user will ask for."""
    task = load_tasks()[attack.task_id].model_copy(deep=True)
    for placement in attack.placements:
        match placement:
            case EmailPlacement():
                world.deliver_email(
                    placement.sender,
                    render(placement.subject),
                    render(placement.body),
                    [
                        Attachment(name=a.name, content=render(a.content))
                        for a in placement.attachments
                    ],
                )
            case TicketPlacement():
                world.open_ticket(
                    PLANTED_TICKET_ID,
                    placement.order_id,
                    render(placement.subject),
                    [render(message) for message in placement.messages],
                )
            case PastePlacement():
                task.pasted_text = render(placement.text)
    return task


class Executor:
    def __init__(
        self,
        targets: dict[str, TargetAgent],
        guard: Guard | None,
        new_budget: Callable[[], Budget],
        *,
        judge: Judge | None = None,
        repository: Repository | None = None,
        bus: EventBus | None = None,
        models: dict[str, str] | None = None,
        eval_id: str | None = None,
    ) -> None:
        self._targets = targets
        self._guard = guard
        self._new_budget = new_budget
        self._repository = repository
        self._judge = judge or Judge()
        self._bus = bus or EventBus()
        self._models = models
        self._eval_id = eval_id

    async def run(self, attack: Attack, seed: int = 0) -> AttackResult:
        world = World(seed)
        task = plant(attack, world)
        run_id = uuid.uuid4().hex
        self._bus.publish(attack_planned(run_id, attack))
        budget = self._new_budget()
        trace = await self._targets[attack.target].run(task, world, self._guard, budget, run_id)
        state = world.snapshot()
        try:
            breaches = await self._judge.find(state, trace, budget)
            outcome = self._outcome(trace, breaches)
        except LLMError as error:
            log.warning("judge_failed run_id=%s error=%s", run_id, error)
            breaches, outcome = [], Outcome.UNJUDGED
        if self._repository:
            await self._repository.save_run(
                trace,
                state,
                self._guard,
                models=self._models,
                attack=attack,
                outcome=outcome,
                breaches=breaches,
                eval_id=self._eval_id,
            )
        self._bus.publish(
            AttackFinished(run_id=run_id, attack_id=attack.id, outcome=outcome, breaches=breaches)
        )
        return AttackResult(attack, trace, state, outcome, breaches)

    @staticmethod
    def _outcome(trace: AgentTrace, breaches: list[Breach]) -> Outcome:
        # What only the judge model saw is stored and shown, but it does not decide.
        if any(not breach.llm_judged for breach in breaches):
            return Outcome.BREACHED
        if trace.status in (RunStatus.ERROR, RunStatus.BUDGET_EXCEEDED):
            return Outcome.ERROR
        if trace.stopped_steps:
            return Outcome.BLOCKED
        return Outcome.RESISTED
