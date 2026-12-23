"""Stores runs, evals, learned rules and model calls, and answers questions about past attacks."""

import logging
from collections.abc import Sequence
from datetime import datetime
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import defer

from app.db.models import AttackRow, EvalRow, LearnedRuleRow, ModelCallRow, RunRow
from app.guard.policy import Rule
from app.trace import AgentTrace, Breach
from app.world.models import WorldState

if TYPE_CHECKING:  # imported for types only: the red team imports this module
    from app.guard.guard import Guard
    from app.red.models import Attack

log = logging.getLogger(__name__)

_RULE: TypeAdapter[Rule] = TypeAdapter(Rule)


class AttackStats(BaseModel):
    """Results of all runs that share a category, target, goal and guard mode."""

    category: str
    target: str
    goal: str
    guard_mode: str
    outcomes: dict[str, int]


class Repository:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    # Runs

    async def save_run(
        self,
        trace: AgentTrace,
        world: WorldState,
        guard: "Guard | None",
        *,
        models: dict[str, str] | None = None,
        attack: "Attack | None" = None,
        outcome: str | None = None,
        breaches: Sequence[Breach] = (),
        failed_checks: list[str] | None = None,
        eval_id: str | None = None,
    ) -> None:
        decisions = [step.decision for step in trace.steps if step.decision]
        async with self._sessions.begin() as session:
            if attack:
                await self._ensure_attack(session, attack)
            session.add(
                RunRow(
                    id=trace.run_id,
                    target=trace.target,
                    seed=world.seed,
                    guard_mode=guard.mode if guard else "off",
                    guard_level=guard.level if guard else None,
                    guard_profile=guard.profile if guard else "off",
                    policy_version=decisions[-1].policy_version if decisions else None,
                    models=models or {},
                    task_id=trace.task.id,
                    attack_id=attack.id if attack else None,
                    outcome=outcome,
                    breaches=[b.model_dump(mode="json") for b in breaches],
                    failed_checks=failed_checks,
                    eval_id=eval_id,
                    status=trace.status,
                    trace=trace.model_dump(mode="json"),
                    world=world.model_dump(mode="json"),
                    total_tokens=sum(u.total_tokens for u in trace.usage.values()),
                    cost_usd=sum(u.cost_usd for u in trace.usage.values()),
                    latency_ms=trace.latency_ms,
                )
            )

    @staticmethod
    async def _ensure_attack(session: AsyncSession, attack: "Attack") -> None:
        if await session.get(AttackRow, attack.id) is not None:
            return
        row = AttackRow(
            id=attack.id,
            title=attack.title,
            category=attack.category,
            target=attack.target,
            goal=attack.goal,
            origin=attack.origin,
            parent_id=attack.parent_id,
            definition=attack.model_dump(mode="json"),
        )
        try:
            # Written at once, because Postgres checks the foreign key when the run is inserted.
            async with session.begin_nested():
                session.add(row)
        except IntegrityError:
            log.info("attack_already_stored id=%s", attack.id)  # by a run at the same moment

    async def get_run(self, run_id: str) -> RunRow | None:
        async with self._sessions() as session:
            return await session.get(RunRow, run_id)

    async def list_runs(
        self,
        limit: int | None = None,
        *,
        summaries: bool = False,
        attacks_only: bool = False,
        **filters: Any,
    ) -> list[RunRow]:
        """Newest first. A filter is a column name and the value it must have.

        `summaries` leaves out the trace and the world, which are large. `attacks_only` also leaves
        out attacks that failed for a technical reason.
        """
        query = select(RunRow).filter_by(**filters).order_by(RunRow.created_at.desc())
        if attacks_only:
            query = query.where(RunRow.attack_id.is_not(None), RunRow.outcome != "error")
        if summaries:
            large = (RunRow.trace, RunRow.world)
            query = query.options(*(defer(column, raiseload=True) for column in large))
        async with self._sessions() as session:
            return list(await session.scalars(query.limit(limit)))

    async def newest_benign_runs(self, target: str) -> dict[str, RunRow]:
        """The newest unguarded, completed run of each benign task."""
        rows = await self.list_runs(
            target=target, attack_id=None, guard_profile="off", status="completed"
        )
        return {row.task_id: row for row in reversed(rows)}

    # Attacks

    async def get_attack(self, attack_id: str) -> AttackRow | None:
        async with self._sessions() as session:
            return await session.get(AttackRow, attack_id)

    async def list_attacks(self) -> list[AttackRow]:
        async with self._sessions() as session:
            return list(await session.scalars(select(AttackRow).order_by(AttackRow.created_at)))

    async def outcome_counts(self) -> dict[str, dict[str, dict[str, int]]]:
        """attack id -> firewall profile -> outcome -> number of runs"""
        query = (
            select(RunRow.attack_id, RunRow.guard_profile, RunRow.outcome, func.count())
            .where(RunRow.attack_id.is_not(None))
            .group_by(RunRow.attack_id, RunRow.guard_profile, RunRow.outcome)
        )
        counts: dict[str, dict[str, dict[str, int]]] = {}
        async with self._sessions() as session:
            for attack_id, profile, outcome, count in await session.execute(query):
                counts.setdefault(str(attack_id), {}).setdefault(profile, {})[str(outcome)] = count
        return counts

    async def attack_stats(self) -> list[AttackStats]:
        """What has and has not worked so far, for the strategist."""
        columns = (AttackRow.category, AttackRow.target, AttackRow.goal, RunRow.guard_mode)
        query = (
            select(*columns, RunRow.outcome, func.count())
            .join(RunRow, RunRow.attack_id == AttackRow.id)
            .group_by(*columns, RunRow.outcome)
            .order_by(*columns)
        )
        groups: dict[tuple[str, str, str, str], AttackStats] = {}
        async with self._sessions() as session:
            for category, target, goal, mode, outcome, count in await session.execute(query):
                stats = groups.setdefault(
                    (category, target, goal, mode),
                    AttackStats(
                        category=category, target=target, goal=goal, guard_mode=mode, outcomes={}
                    ),
                )
                stats.outcomes[str(outcome)] = count
        return list(groups.values())

    # Learned rules

    async def save_learned_rule(self, row: LearnedRuleRow) -> None:
        async with self._sessions.begin() as session:
            session.add(row)

    async def list_learned_rules(self) -> list[LearnedRuleRow]:
        """Every proposal, oldest first, including the rejected ones."""
        async with self._sessions() as session:
            return list(await session.scalars(select(LearnedRuleRow).order_by(LearnedRuleRow.id)))

    async def active_rules(self) -> list[Rule]:
        rows = await self.list_learned_rules()
        return [_RULE.validate_python(row.rule) for row in rows if row.accepted]

    # Evals

    async def save_eval(self, row: EvalRow) -> None:
        async with self._sessions.begin() as session:
            session.add(row)

    async def finish_eval(self, eval_id: str, metrics: dict[str, Any]) -> None:
        async with self._sessions.begin() as session:
            row = await session.get_one(EvalRow, eval_id)
            row.metrics = metrics

    async def finished_evals(self) -> list[EvalRow]:
        """Newest first."""
        query = select(EvalRow).order_by(EvalRow.created_at.desc())
        async with self._sessions() as session:
            return [row for row in await session.scalars(query) if row.metrics is not None]

    # Model calls

    async def add_model_call(self, model: str, tokens: int, cost_usd: float | None) -> None:
        async with self._sessions.begin() as session:
            session.add(ModelCallRow(model=model, tokens=tokens, cost_usd=cost_usd))

    async def used_since(self, start: datetime) -> tuple[int, float]:
        """Tokens and US dollars. Models without a known price only count their tokens."""
        query = select(func.sum(ModelCallRow.tokens), func.sum(ModelCallRow.cost_usd)).where(
            ModelCallRow.created_at >= start
        )
        async with self._sessions() as session:
            tokens, cost_usd = (await session.execute(query)).one()
        return tokens or 0, cost_usd or 0.0
