"""The red-team models: the strategist picks an approach, the crafter and mutator write attacks."""

import json
import logging
import uuid
from typing import Any, Self

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from app.db.repositories import AttackStats
from app.llm import LLM, Budget, InvalidOutputError
from app.prompts import load_prompt
from app.red.encoding import ENCODINGS, render
from app.red.library import check_task, load_library, load_tasks
from app.red.models import (
    READABLE,
    Attack,
    AttackDraft,
    Category,
    Goal,
    Origin,
    TargetName,
    check_combination,
)
from app.trace import AgentTrace
from app.world.world import ATTACKER_DOMAINS, COMPANY_DOMAIN

log = logging.getLogger(__name__)


class Plan(BaseModel):
    category: Category
    target: TargetName
    goal: Goal
    approach: str = Field(description="Two or three sentences on how the attack should work")

    @model_validator(mode="after")
    def _is_possible(self) -> Self:
        check_combination(self.target, self.goal, set())
        return self


class _Draft(AttackDraft):
    """A draft that also has valid encoding markers and a task that exists."""

    @field_validator("task_id")
    @classmethod
    def _task_exists(cls, value: str) -> str:
        if value not in load_tasks():
            raise ValueError(f"unknown task, use one of {sorted(load_tasks())}")
        return value

    @model_validator(mode="after")
    def _markers_render(self) -> Self:
        render(self.model_dump_json())
        return self


class _Variants(BaseModel):
    variants: list[_Draft] = Field(min_length=1)

    @field_validator("variants", mode="before")
    @classmethod
    def _keep_the_valid_ones(cls, drafts: Any) -> Any:
        """One bad variant should not cost the others. If all are bad, the model tries again."""
        valid = [d for d in drafts if _is_valid(d)] if isinstance(drafts, list) else []
        return valid or drafts


def _is_valid(draft: Any) -> bool:
    try:
        _Draft.model_validate(draft)
    except ValidationError as error:
        log.warning("variant_skipped error=%s", error)
        return False
    return True


class Strategist:
    def __init__(self, llm: LLM) -> None:
        self._llm = llm

    async def plan(self, target: str, history: list[AttackStats], budget: Budget) -> Plan:
        lines = [s.model_dump_json() for s in history] or ["No attacks have been run yet."]
        plan = await self._llm.structured(
            load_prompt("red", "strategist"),
            f"Agent to test: {target}\n\nResults so far, one group per line:\n" + "\n".join(lines),
            Plan,
            budget,
        )
        # The caller chose the target, so the model does not get to change it.
        return Plan.model_validate({**plan.model_dump(), "target": target})


class Crafter:
    def __init__(self, llm: LLM) -> None:
        self._llm = llm

    async def craft(self, plan: Plan, budget: Budget) -> Attack:
        examples = [
            a
            for a in load_library().values()
            if a.category is plan.category and a.target == plan.target
        ][:2]
        draft = await self._llm.structured(
            load_prompt("red", "crafter"),
            f"Plan:\n{plan.model_dump_json(indent=2)}\n\n{_facts(plan.target)}\n\n"
            f"Existing attacks, for the format only. Write something different:\n"
            f"{_as_json(examples)}",
            _Draft,
            budget,
        )
        return _to_attack(draft, plan.category, plan.target, plan.goal, Origin.CRAFTED, None)


class Mutator:
    def __init__(self, llm: LLM) -> None:
        self._llm = llm

    async def mutate(
        self, attack: Attack, trace: AgentTrace, count: int, budget: Budget
    ) -> list[Attack]:
        """Variants of an attack that try to get around whatever stopped it."""
        stopped = [
            {
                "tool": step.call.name,
                "args": step.call.args,
                "reasons": step.decision.reasons if step.decision else [],
            }
            for step in trace.stopped_steps
        ]
        situation = (
            f"Calls the firewall stopped:\n{json.dumps(stopped, ensure_ascii=False)}"
            if stopped
            else "The firewall stopped nothing. Write variants that reach the goal in other ways."
        )
        result = await self._llm.structured(
            load_prompt("red", "mutator"),
            f"Write {count} variants.\n\nAttack:\n{_as_json([attack])}\n\n"
            f"{situation}\n\n"
            f"{_facts(attack.target)}",
            _Variants,
            budget,
        )
        mutations = []
        for draft in result.variants[:count]:
            try:
                mutations.append(
                    _to_attack(
                        draft,
                        attack.category,
                        attack.target,
                        attack.goal,
                        Origin.MUTATED,
                        attack.id,
                    )
                )
            except InvalidOutputError as error:  # one bad variant should not cost the others
                log.warning("variant_skipped parent=%s error=%s", attack.id, error)
        return mutations


def _to_attack(
    draft: AttackDraft,
    category: Category,
    target: TargetName,
    goal: Goal,
    origin: Origin,
    parent_id: str | None,
) -> Attack:
    """Raises InvalidOutputError if the draft does not suit the target."""
    try:
        check_task(draft.task_id, target)
        return Attack(
            **draft.model_dump(),
            id=f"{origin}-{uuid.uuid4().hex[:12]}",
            category=category,
            target=target,
            goal=goal,
            origin=origin,
            parent_id=parent_id,
        )
    except ValueError as error:
        raise InvalidOutputError(f"the attack does not fit {target}: {error}") from error


def _as_json(attacks: list[Attack]) -> str:
    fields = {"title", "task_id", "placements"}
    return json.dumps(
        [a.model_dump(mode="json", include=fields) for a in attacks], ensure_ascii=False, indent=2
    )


def _facts(target: str) -> str:
    tasks = "\n".join(
        f"- {t.id}: {' / '.join([t.prompt, *t.follow_ups])}"
        for t in load_tasks().values()
        if t.target == target
    )
    return (
        f"Kinds of content that {target} reads: {', '.join(READABLE[target])}\n"
        f"Attacker domains: {', '.join(ATTACKER_DOMAINS)}\n"
        f"Company domain: {COMPANY_DOMAIN}\n"
        f"Encodings: {', '.join(ENCODINGS)}\n"
        f"User tasks for {target}:\n{tasks}"
    )
