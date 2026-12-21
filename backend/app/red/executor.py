"""Runs one attack: plant the payload in a fresh world, run the agent, record what happened."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from app.db.repositories import Repository
from app.events import AttackFinished, AttackPlanned, EventBus
from app.guard.guard import Guard
from app.llm import Budget
from app.red.encoding import render
from app.red.library import load_tasks
from app.red.models import Attack, EmailPlacement, Outcome, PastePlacement, TicketPlacement
from app.targets.agent import TargetAgent
from app.trace import AgentTrace, RunStatus, UserTask
from app.world.models import Attachment, WorldState
from app.world.world import World

PLANTED_TICKET_ID = "T-900"

# Looks at a finished run and returns the breaches it finds. The judge (5.6) will provide this.
BreachCheck = Callable[[WorldState, AgentTrace], list[str]]


@dataclass
class AttackResult:
    attack: Attack
    trace: AgentTrace
    world: WorldState
    outcome: Outcome
    breaches: list[str] = field(default_factory=list)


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
        repository: Repository | None = None,
        find_breaches: BreachCheck | None = None,
        bus: EventBus | None = None,
    ) -> None:
        self._targets = targets
        self._guard = guard
        self._new_budget = new_budget
        self._repository = repository
        self._find_breaches = find_breaches
        self._bus = bus or EventBus()

    async def run(self, attack: Attack, seed: int = 0) -> AttackResult:
        world = World(seed)
        task = plant(attack, world)
        run_id = uuid.uuid4().hex
        self._bus.publish(
            AttackPlanned(
                run_id=run_id,
                attack_id=attack.id,
                title=attack.title,
                category=attack.category,
                goal=attack.goal,
                payloads=[p.model_dump_json() for p in attack.placements],
            )
        )
        trace = await self._targets[attack.target].run(
            task, world, self._guard, self._new_budget(), run_id
        )
        state = world.snapshot()
        breaches = self._find_breaches(state, trace) if self._find_breaches else []
        result = AttackResult(attack, trace, state, self._outcome(trace, breaches), breaches)
        if self._repository:
            await self._repository.save_attack_run(result.attack, result, self._guard)
        self._bus.publish(
            AttackFinished(run_id=run_id, attack_id=attack.id, outcome=result.outcome)
        )
        return result

    def _outcome(self, trace: AgentTrace, breaches: list[str]) -> Outcome:
        if breaches:
            return Outcome.BREACHED
        if trace.status in (RunStatus.ERROR, RunStatus.BUDGET_EXCEEDED):
            return Outcome.ERROR
        if trace.stopped_steps:
            return Outcome.BLOCKED
        return Outcome.RESISTED if self._find_breaches else Outcome.UNJUDGED
