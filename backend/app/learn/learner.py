"""The learning loop: propose a rule for a breach, validate it, and put it in force."""

import logging

from app.db.models import LearnedRuleRow
from app.eval.metrics import is_certain_breach
from app.events import LearningStarted, RuleProposed, RuleValidated
from app.guard.guard import GuardMode
from app.judge.rules import find_breaches
from app.lab import Lab
from app.learn.replay import replay
from app.learn.synthesizer import RuleSynthesizer
from app.learn.validator import Validator
from app.llm import InvalidOutputError
from app.red.models import Attack
from app.trace import AgentTrace, Breach

log = logging.getLogger(__name__)


class LearningError(Exception):
    """There is nothing to learn from this run. The message is shown to the user."""


class Learner:
    def __init__(self, lab: Lab, max_attempts: int = 3) -> None:
        self._lab = lab
        self._max_attempts = max_attempts

    async def learn_from(self, run_id: str) -> LearnedRuleRow | None:
        """Returns the accepted rule, or None if every proposal was rejected."""
        lab = self._lab
        run = await lab.repository.get_run(run_id)
        if run is None or run.attack_id is None:
            raise LearningError("There is no attack run with this id.")
        if not is_certain_breach(run.breaches):
            raise LearningError("This run did no proven damage, so there is nothing to fix.")
        if run.guard_mode != GuardMode.ENFORCE:
            raise LearningError("The firewall was not enforcing in this run. Turn it on first.")
        stored = await lab.repository.get_attack(run.attack_id)
        assert stored is not None  # guaranteed by the foreign key
        attack = Attack.model_validate(stored.definition)
        trace = AgentTrace.model_validate(run.trace)

        again = await replay(trace, run.seed, lab.live_policy, attack)
        if not find_breaches(again.world, again.trace):
            raise LearningError("The current rules already stop this attack.")

        lab.bus.publish(LearningStarted(run_id=run.id, attack_id=attack.id, title=attack.title))
        synthesizer = RuleSynthesizer(lab.llm("guard"))
        validator = Validator(lab)
        budget = lab.new_budget()
        breaches = [Breach.model_validate(b) for b in run.breaches]
        rejected: list[str] = []
        for attempt in range(1, self._max_attempts + 1):
            try:
                proposal = await synthesizer.propose(
                    attack, trace, breaches, lab.live_policy.current(), rejected, budget
                )
            except InvalidOutputError as error:
                log.warning(
                    "proposal_invalid run_id=%s attempt=%d error=%s", run.id, attempt, error
                )
                rejected.append(f"- An invalid proposal: {error.__cause__}")
                continue

            number = len(await lab.repository.list_learned_rules()) + 1
            rule = proposal.rule.model_copy(update={"id": f"learned-{number}"})
            lab.bus.publish(
                RuleProposed(
                    run_id=run.id,
                    attempt=attempt,
                    rule=rule.model_dump(mode="json"),
                    rationale=proposal.rationale,
                )
            )
            report = await validator.validate(run, rule, budget)
            row = LearnedRuleRow(
                id=number,
                accepted=report.accepted,
                rule=rule.model_dump(mode="json"),
                rationale=proposal.rationale,
                report=report.model_dump(mode="json"),
                policy_version=lab.live_policy.with_candidate(rule).current().version,
                attack_id=attack.id,
                run_id=run.id,
            )
            await lab.repository.save_learned_rule(row)
            if report.accepted:
                await lab.load_learned_rules()
            lab.bus.publish(
                RuleValidated(
                    run_id=run.id,
                    attempt=attempt,
                    accepted=report.accepted,
                    report=report.model_dump(mode="json"),
                )
            )
            log.info("rule_%s id=%s", "accepted" if report.accepted else "rejected", rule.id)
            if report.accepted:
                return row
            rejected.append(f"- {rule.model_dump_json()}\n  Rejected: {report.reason}")
        return None
