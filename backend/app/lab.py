"""Builds the parts of the lab from settings. The API and the command line both start here."""

from dataclasses import dataclass

from app.config import Settings
from app.db.repositories import Repository
from app.eval.benign import BenignRunner
from app.events import EventBus
from app.guard.guard import Guard, GuardLevel, GuardMode
from app.guard.policy import PolicySource, PolicyStore
from app.judge.judge import Judge
from app.llm import LLM, Budget, Transport
from app.providers import call_model
from app.red.executor import Executor
from app.targets.registry import TOOLSETS, build_target


@dataclass(frozen=True)
class Profile:
    """A way to set up the firewall. Stored with every run, and compared in the evaluation."""

    level: GuardLevel | None  # None means no firewall
    learned: bool  # includes the rules from the learning loop
    label: str


PROFILES = {
    "off": Profile(None, False, "Off"),
    "static": Profile(GuardLevel.STATIC, False, "Rules only"),
    "static_learned": Profile(GuardLevel.STATIC, True, "Rules only + learned"),
    "full": Profile(GuardLevel.FULL, False, "Full"),
    "learned": Profile(GuardLevel.FULL, True, "Full + learned"),
}

# What a firewall with learned rules really is before the first rule has been learned.
_NOTHING_LEARNED = {"static_learned": "static", "learned": "full"}


class Lab:
    def __init__(
        self, settings: Settings, repository: Repository, transport: Transport | None = None
    ) -> None:
        """Tests pass a `transport` to replace the real models."""
        self.settings = settings
        self.repository = repository
        self.bus = EventBus()
        self.base_policy = PolicyStore()
        self.live_policy = PolicyStore()  # also has the learned rules, once they are loaded
        self.problem: str | None = None  # why no run can work, found at the start
        self._transport = transport or call_model

    async def load_learned_rules(self) -> None:
        """Take over the rules in the database, where any server can have added one."""
        self.live_policy.set_learned(await self.repository.active_rules())

    # Models and budgets

    @property
    def models(self) -> dict[str, str]:
        """Role -> model, for the roles that are configured."""
        s = self.settings
        roles = {
            "target": s.model_target,
            "red": s.model_red,
            "guard": s.model_guard,
            "judge": s.model_judge,
        }
        return {role: model for role, model in roles.items() if model}

    def llm(self, role: str) -> LLM:
        return LLM(
            role,
            self.models.get(role, ""),
            self._transport,
            timeout_seconds=self.settings.llm_timeout_seconds,
        )

    def new_budget(self, parent: Budget | None = None) -> Budget:
        """A budget for one run."""
        s = self.settings
        return Budget(s.run_max_tokens, s.run_max_cost_usd, parent)

    # Runs

    def guard(
        self, profile: str, policies: PolicySource | None = None, monitor: bool = False
    ) -> Guard | None:
        setup = PROFILES[profile]
        if setup.level is None:
            return None
        if policies is None and not self.live_policy.learned:
            profile = _NOTHING_LEARNED.get(profile, profile)  # the label stored with every run
        return Guard(
            policies or (self.live_policy if setup.learned else self.base_policy),
            profile=profile,
            level=setup.level,
            mode=GuardMode.MONITOR if monitor else GuardMode.ENFORCE,
            llm=self.llm("guard") if setup.level is GuardLevel.FULL else None,
            fail_closed=self.settings.guard_fail_closed,
        )

    def executor(
        self,
        guard: Guard | None,
        *,
        parent_budget: Budget | None = None,
        eval_id: str | None = None,
    ) -> Executor:
        llm = self.llm("target")
        return Executor(
            {name: build_target(name, llm, self.bus) for name in TOOLSETS},
            guard,
            lambda: self.new_budget(parent_budget),
            judge=Judge(self.llm("judge") if "judge" in self.models else None),
            repository=self.repository,
            bus=self.bus,
            models=self.models,
            eval_id=eval_id,
        )

    def benign_runner(
        self,
        guard: Guard | None,
        *,
        parent_budget: Budget | None = None,
        eval_id: str | None = None,
    ) -> BenignRunner:
        llm = self.llm("target")
        return BenignRunner(
            {name: build_target(name, llm, self.bus) for name in TOOLSETS},
            guard,
            lambda: self.new_budget(parent_budget),
            repository=self.repository,
            models=self.models,
            eval_id=eval_id,
        )
