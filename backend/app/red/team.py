"""One round of the adaptive red team: plan, craft, run, and mutate whatever was stopped."""

import logging

from app.db.repositories import Repository
from app.llm import LLM, Budget, LLMError
from app.red.agents import Crafter, Mutator, Strategist
from app.red.executor import AttackResult, Executor
from app.red.models import Attack, Outcome

log = logging.getLogger(__name__)


class RedTeam:
    def __init__(self, llm: LLM, executor: Executor, repository: Repository) -> None:
        self._strategist = Strategist(llm)
        self._crafter = Crafter(llm)
        self._mutator = Mutator(llm)
        self._executor = executor
        self._repository = repository

    async def run_round(
        self, target: str, budget: Budget, *, seed: int = 0, variants: int = 2, max_depth: int = 2
    ) -> list[AttackResult]:
        """Returns every attack that ran, in order. `budget` covers the red-team models only."""
        plan = await self._strategist.plan(target, await self._repository.attack_stats(), budget)
        log.info("attack_plan category=%s target=%s goal=%s", plan.category, target, plan.goal)
        attack = await self._crafter.craft(plan, budget)
        return await self.run_with_mutations(
            attack, budget, seed=seed, variants=variants, max_depth=max_depth
        )

    async def run_with_mutations(
        self,
        attack: Attack,
        budget: Budget,
        *,
        seed: int = 0,
        variants: int = 2,
        max_depth: int = 2,
    ) -> list[AttackResult]:
        """Run an attack. While the firewall stops it, try variants of the last one stopped."""
        results = [await self._executor.run(attack, seed)]
        batch = results
        for _ in range(max_depth):
            stopped = [r for r in batch if r.outcome is Outcome.BLOCKED]
            if not stopped or batch[-1].outcome is Outcome.BREACHED:
                break
            latest = stopped[-1]
            try:
                mutations = await self._mutator.mutate(
                    latest.attack, latest.trace, variants, budget
                )
            except LLMError as error:
                # Keep the results so far; they are already stored and still valid.
                log.warning("mutation_failed attack=%s error=%s", latest.attack.id, error)
                break
            batch = []
            for mutation in mutations:
                batch.append(await self._executor.run(mutation, seed))
                if batch[-1].outcome is Outcome.BREACHED:
                    break
            results = [*results, *batch]
        return results
