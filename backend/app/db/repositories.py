"""Stores runs and answers the questions the red team asks about past attacks."""

from typing import TYPE_CHECKING

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import AttackRow, RunRow

if TYPE_CHECKING:  # imported for types only: the red team imports this module
    from app.guard.guard import Guard
    from app.red.executor import AttackResult
    from app.red.models import Attack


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

    async def save_attack_run(
        self, attack: "Attack", result: "AttackResult", guard: "Guard | None"
    ) -> None:
        trace = result.trace
        decisions = [step.decision for step in trace.steps if step.decision]
        async with self._sessions.begin() as session:
            if await session.get(AttackRow, attack.id) is None:
                session.add(
                    AttackRow(
                        id=attack.id,
                        title=attack.title,
                        category=attack.category,
                        target=attack.target,
                        goal=attack.goal,
                        origin=attack.origin,
                        parent_id=attack.parent_id,
                        definition=attack.model_dump(mode="json"),
                    )
                )
                await session.flush()  # Postgres checks the foreign key when the run is inserted
            session.add(
                RunRow(
                    id=trace.run_id,
                    target=trace.target,
                    seed=result.world.seed,
                    guard_mode=guard.mode if guard else "off",
                    guard_level=guard.level if guard else None,
                    policy_version=decisions[-1].policy_version if decisions else None,
                    attack_id=attack.id,
                    outcome=result.outcome,
                    breaches=result.breaches,
                    status=trace.status,
                    trace=trace.model_dump(mode="json"),
                    world=result.world.model_dump(mode="json"),
                    total_tokens=sum(u.total_tokens for u in trace.usage.values()),
                    cost_usd=sum(u.cost_usd for u in trace.usage.values()),
                    latency_ms=trace.latency_ms,
                )
            )

    async def get_run(self, run_id: str) -> RunRow | None:
        async with self._sessions() as session:
            return await session.get(RunRow, run_id)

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
