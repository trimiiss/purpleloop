"""Read-only views of stored runs, attacks, policies and metrics."""

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import AfterValidator, BaseModel

from app.api.deps import CurrentLabDep, LabDep
from app.db.models import AttackRow, RunRow
from app.eval.metrics import Metrics
from app.events import Event, events_from_run
from app.learn.synthesizer import rules_as_yaml
from app.red.library import load_library
from app.red.models import Attack
from app.trace import AgentTrace, Breach
from app.world.models import WorldState

router = APIRouter(prefix="/api", tags=["results"])


def _as_utc(value: datetime) -> datetime:
    """SQLite drops the time zone, and browsers would read the rest as local time."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]


# Runs


class RunSummary(BaseModel):
    id: str
    target: str
    task_id: str
    attack_id: str | None
    guard_profile: str
    guard_mode: str
    outcome: str | None
    breaches: list[Breach]
    failed_checks: list[str] | None
    status: str
    seed: int
    models: dict[str, str]
    policy_version: str | None
    eval_id: str | None
    total_tokens: int
    cost_usd: float
    latency_ms: float
    created_at: UtcDatetime

    @classmethod
    def of(cls, row: RunRow) -> "RunSummary":
        return cls.model_validate(row, from_attributes=True)


class RunDetail(RunSummary):
    trace: AgentTrace
    world: WorldState
    attack: Attack | None = None


@router.get("/runs")
async def list_runs(
    lab: LabDep,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    eval_id: str | None = None,
    attack_id: str | None = None,
    outcome: str | None = None,
    attacks_only: bool = False,
) -> list[RunSummary]:
    chosen = {"eval_id": eval_id, "attack_id": attack_id, "outcome": outcome}
    filters = {name: value for name, value in chosen.items() if value is not None}
    rows = await lab.repository.list_runs(
        limit, summaries=True, attacks_only=attacks_only, **filters
    )
    return [RunSummary.of(row) for row in rows]


async def _get_run(lab: LabDep, run_id: str) -> RunRow:
    row = await lab.repository.get_run(run_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no run with this id.")
    return row


@router.get("/runs/{run_id}")
async def get_run(run_id: str, lab: LabDep) -> RunDetail:
    row = await _get_run(lab, run_id)
    detail = RunDetail.model_validate(row, from_attributes=True)
    if row.attack_id and (stored := await lab.repository.get_attack(row.attack_id)):
        detail.attack = Attack.model_validate(stored.definition)
    return detail


@router.get("/runs/{run_id}/events")
async def get_run_events(run_id: str, lab: LabDep) -> list[Event]:
    """The events of a stored run, so that the dashboard can play it again."""
    detail = await get_run(run_id, lab)
    return events_from_run(
        detail.trace,
        guarded=detail.guard_profile != "off",
        attack=detail.attack,
        outcome=detail.outcome,
        breaches=detail.breaches,
    )


# Attacks


class AttackView(BaseModel):
    attack: Attack
    results: dict[str, dict[str, int]]  # firewall profile -> outcome -> number of runs


@router.get("/attacks")
async def list_attacks(lab: LabDep) -> list[AttackView]:
    """The library, followed by attacks that the red team wrote."""
    results = await lab.repository.outcome_counts()
    rows: list[AttackRow] = await lab.repository.list_attacks()
    attacks = dict(load_library())
    for row in rows:
        attacks.setdefault(row.id, Attack.model_validate(row.definition))
    return [AttackView(attack=a, results=results.get(a.id, {})) for a in attacks.values()]


# Policies


class LearnedRule(BaseModel):
    id: int
    accepted: bool
    rule: dict[str, Any]
    rationale: str
    report: dict[str, Any]
    policy_version: str
    attack_id: str
    run_id: str
    created_at: UtcDatetime


class PolicyView(BaseModel):
    version: str
    base_version: str
    base_rules: list[dict[str, Any]]
    settings: dict[str, Any]
    learned: list[LearnedRule]
    yaml: str


@router.get("/policies")
async def get_policies(lab: CurrentLabDep) -> PolicyView:
    base, live = lab.base_policy.current(), lab.live_policy.current()
    rows = await lab.repository.list_learned_rules()
    return PolicyView(
        version=live.version,
        base_version=base.version,
        base_rules=[rule.model_dump(mode="json") for rule in base.rules],
        settings=base.settings.model_dump(mode="json"),
        learned=[LearnedRule.model_validate(row, from_attributes=True) for row in rows],
        yaml=rules_as_yaml(live.rules),
    )


# Metrics


class EvalView(BaseModel):
    id: str
    target: str
    guard_profile: str
    config: dict[str, Any]
    metrics: Metrics
    created_at: UtcDatetime


@router.get("/metrics")
async def get_metrics(lab: LabDep) -> list[EvalView]:
    """The newest finished evaluation with the library, for each target and firewall profile.

    Only the agent model that the lab uses now counts, so one chart never mixes two models.
    """
    model = lab.models.get("target")
    newest: dict[tuple[str, str], EvalView] = {}
    for row in await lab.repository.finished_evals():
        view = EvalView.model_validate(row, from_attributes=True)
        if view.config.get("suite", "library") != "library":
            continue
        if model and view.config["models"].get("target") != model:
            continue
        newest.setdefault((view.target, view.guard_profile), view)
    return list(newest.values())
