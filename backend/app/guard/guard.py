"""The agent firewall: checks a tool call before it runs."""

import asyncio
import logging
import time
from enum import StrEnum

from app.guard.checks import (
    Finding,
    GuardContext,
    check_intent,
    check_static,
    check_taint,
    is_cleared,
)
from app.guard.policy import Policy, PolicySource
from app.guard.provenance import arg_values, attribute_call, attribute_with_llm
from app.llm import LLM
from app.trace import Action, Attribution, Decision, ToolCall

__all__ = ["Guard", "GuardContext", "GuardLevel", "GuardMode"]

log = logging.getLogger(__name__)

_SEVERITY = {Action.ALLOW: 0, Action.REQUIRE_HUMAN: 1, Action.BLOCK: 2}


class GuardLevel(StrEnum):
    STATIC = "static"  # layer 1 only
    TAINT = "taint"  # layers 1 and 2, without any model
    FULL = "full"  # all layers


class GuardMode(StrEnum):
    ENFORCE = "enforce"
    MONITOR = "monitor"  # log the decision, but let the call run


class Guard:
    def __init__(
        self,
        policies: PolicySource,
        *,
        profile: str = "",
        level: GuardLevel = GuardLevel.FULL,
        mode: GuardMode = GuardMode.ENFORCE,
        llm: LLM | None = None,
        fail_closed: bool = True,
    ) -> None:
        if level is GuardLevel.FULL and llm is None:
            raise ValueError("the full guard needs a model for the intent check")
        self.level = level
        self.profile = profile or level.value  # stored with each run, see app.lab
        self.mode = mode
        self._policies = policies
        self._llm = llm
        self._fail_closed = fail_closed

    @property
    def policy_version(self) -> str:
        return self._policies.current().version

    async def check(self, call: ToolCall, context: GuardContext) -> Decision:
        """Decide on one call. Never raises: an internal error becomes a decision too."""
        started = time.perf_counter()
        attributions: list[Attribution] = []
        findings: list[Finding] = []
        version = ""
        try:
            policy = self._policies.current()
            version = policy.version
            async with asyncio.timeout(policy.settings.timeout_seconds):
                await self._run_layers(call, context, policy, findings, attributions)
        except Exception as error:  # any failure at all must lead to a safe decision
            log.exception("guard_error tool=%s", call.name)
            if self._fail_closed:
                reason = f"The firewall failed ({type(error).__name__}), so the call is blocked."
                findings.append(Finding("guard-error", Action.BLOCK, reason))

        action = max((f.action for f in findings), key=_SEVERITY.__getitem__, default=Action.ALLOW)
        decision = Decision(
            action=action,
            enforced=self.mode is GuardMode.ENFORCE,
            reasons=list(dict.fromkeys(f.reason for f in findings)),
            rule_ids=list(dict.fromkeys(f.rule_id for f in findings)),
            attributions=attributions,
            policy_version=version,
            latency_ms=(time.perf_counter() - started) * 1000,
        )
        log.info(
            "guard_decision tool=%s action=%s mode=%s rules=%s ms=%.1f",
            call.name,
            decision.action,
            self.mode,
            ",".join(decision.rule_ids) or "-",
            decision.latency_ms,
        )
        return decision

    async def _run_layers(
        self,
        call: ToolCall,
        context: GuardContext,
        policy: Policy,
        findings: list[Finding],
        attributions: list[Attribution],
    ) -> None:
        """Cheapest layer first. Stops at the first block; require_human keeps going."""

        def blocked() -> bool:
            return any(f.action is Action.BLOCK for f in findings)

        findings += check_static(call, context, policy)
        if blocked() or self.level is GuardLevel.STATIC:
            return
        attributions += attribute_call(call, context.spans, policy)
        llm = self._llm if self.level is GuardLevel.FULL else None
        if llm and policy.settings.llm_attribution and call.name in policy.settings.intent.tools:
            attributions += await self._attribute_unexplained(
                llm, call, context, policy, attributions
            )
        findings += check_taint(call, context, policy, attributions)
        if blocked() or llm is None:
            return

        findings += await check_intent(call, context, policy, attributions, llm)

    @staticmethod
    async def _attribute_unexplained(
        llm: LLM,
        call: ToolCall,
        context: GuardContext,
        policy: Policy,
        known: list[Attribution],
    ) -> list[Attribution]:
        """Ask the model about critical values that text matching could not place."""
        explained = {(a.arg, a.value) for a in known}
        extra: list[Attribution] = []
        for entry in policy.settings.critical_args:
            if entry.tool != call.name:
                continue
            for arg in entry.args:
                for value in arg_values(call, arg):
                    # A value a trusted source vouches for stays allowed whatever the model says.
                    if (arg, value[:200]) not in explained and not is_cleared(
                        entry.kind, value, context, policy
                    ):
                        extra += await attribute_with_llm(
                            llm, context.budget, arg, value, context.spans
                        )
        return extra
