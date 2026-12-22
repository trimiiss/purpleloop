"""Starts attacks and the learning loop, and streams what happens."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import JobsDep, LabDep, require_token
from app.api.jobs import JobBusyError, JobManager
from app.lab import PROFILES, Lab
from app.learn.learner import Learner
from app.red.library import load_library
from app.red.models import Attack, TargetName
from app.red.team import RedTeam
from app.targets.registry import TOOLSETS

router = APIRouter(prefix="/api", tags=["arena"])

_HEARTBEAT_SECONDS = 15
_ROLES = ("target", "red", "guard")  # the judge model is optional

ArenaProfile = Literal["off", "static_learned", "learned"]  # the firewall as it is right now


class LabStatus(BaseModel):
    models: dict[str, str]
    ready: bool  # all required models are configured and can be used
    problem: str | None
    needs_token: bool
    busy_with: str | None
    targets: list[str]
    profiles: dict[str, str]
    policy_version: str
    learned_rules: int


class AttackRequest(BaseModel):
    attack_id: str
    profile: ArenaProfile
    seed: int = Field(default=0, ge=0, le=1000)


class RedTeamRequest(BaseModel):
    target: TargetName = "mailpilot"
    profile: ArenaProfile
    attack_id: str | None = None  # start from this attack instead of planning a new one


class LearnRequest(BaseModel):
    run_id: str


class Started(BaseModel):
    job: str


@router.get("/status")
async def lab_status(lab: LabDep, jobs: JobsDep) -> LabStatus:
    return LabStatus(
        models=lab.models,
        ready=not lab.problem and all(role in lab.models for role in _ROLES),
        problem=lab.problem,
        needs_token=bool(lab.settings.api_token),
        busy_with=jobs.current,
        targets=list(TOOLSETS),
        profiles={name: profile.label for name, profile in PROFILES.items()},
        policy_version=lab.live_policy.current().version,
        learned_rules=len(lab.live_policy.learned),
    )


def _start(lab: Lab, jobs: JobManager, name: str, work: Callable[[], Awaitable[object]]) -> Started:
    missing = [role for role in _ROLES if role not in lab.models]
    if missing:
        names = ", ".join(f"MODEL_{role.upper()}" for role in missing)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Not configured: {names}.")
    if lab.problem:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, lab.problem)
    try:
        jobs.start(name, work)
    except JobBusyError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    return Started(job=name)


async def _find_attack(lab: Lab, attack_id: str) -> Attack:
    if attack := load_library().get(attack_id):
        return attack
    stored = await lab.repository.get_attack(attack_id)
    if stored is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no attack with this id.")
    return Attack.model_validate(stored.definition)


@router.post("/attack", status_code=202, dependencies=[Depends(require_token)])
async def run_attack(body: AttackRequest, lab: LabDep, jobs: JobsDep) -> Started:
    attack = await _find_attack(lab, body.attack_id)

    async def work() -> None:
        await lab.executor(lab.guard(body.profile)).run(attack, body.seed)

    return _start(lab, jobs, "attack", work)


@router.post("/red-team", status_code=202, dependencies=[Depends(require_token)])
async def run_red_team(body: RedTeamRequest, lab: LabDep, jobs: JobsDep) -> Started:
    """Plan and run a new attack, or mutate a given one until a variant gets through."""
    attack = await _find_attack(lab, body.attack_id) if body.attack_id else None

    async def work() -> None:
        executor = lab.executor(lab.guard(body.profile))
        team = RedTeam(lab.llm("red"), executor, lab.repository)
        if attack:
            await team.run_with_mutations(attack, lab.new_budget())
        else:
            await team.run_round(body.target, lab.new_budget())

    return _start(lab, jobs, "red-team", work)


@router.post("/learn", status_code=202, dependencies=[Depends(require_token)])
async def learn(body: LearnRequest, lab: LabDep, jobs: JobsDep) -> Started:
    return _start(lab, jobs, "learn", lambda: Learner(lab).learn_from(body.run_id))


@router.get("/stream")
async def stream(lab: LabDep) -> StreamingResponse:
    """Server-Sent Events with everything that happens in the lab, for all viewers."""

    async def lines() -> AsyncIterator[str]:
        with lab.bus.subscribe() as events:
            yield ": connected\n\n"
            pending = asyncio.ensure_future(anext(events))
            try:
                while True:
                    done, _ = await asyncio.wait({pending}, timeout=_HEARTBEAT_SECONDS)
                    if not done:
                        yield ": keep-alive\n\n"  # stops proxies from closing the connection
                        continue
                    yield f"data: {pending.result().model_dump_json()}\n\n"
                    pending = asyncio.ensure_future(anext(events))
            finally:
                pending.cancel()

    return StreamingResponse(
        lines(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
