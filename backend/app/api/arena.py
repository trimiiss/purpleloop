"""Starts attacks and the learning loop, and streams what happens."""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.deps import CurrentLabDep, JobsDep, JobStoreDep, require_token
from app.api.jobs import JobManager, Work
from app.db.jobs import JobBusyError
from app.lab import PROFILES, Lab
from app.learn.learner import Learner
from app.red.library import load_library
from app.red.models import Attack, TargetName
from app.red.team import RedTeam
from app.targets.registry import TOOLSETS

router = APIRouter(prefix="/api", tags=["arena"])

_HEARTBEAT_SECONDS = 15  # stops proxies from closing a connection without any news
_POLL_SECONDS = 0.4
_ROLES = ("target", "red", "guard")  # the judge model is optional

_NO_BUFFERING = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}

ArenaProfile = Literal["off", "static_learned", "learned"]  # the firewall as it is right now


class LabStatus(BaseModel):
    models: dict[str, str]
    ready: bool  # all required models are configured and can be used
    problem: str | None
    needs_token: bool
    busy_with: str | None
    job_id: int | None  # the running job, to watch it live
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
    id: int
    job: str


@router.get("/status")
async def lab_status(lab: CurrentLabDep, store: JobStoreDep) -> LabStatus:
    running = await store.running()
    return LabStatus(
        models=lab.models,
        ready=not lab.problem and all(role in lab.models for role in _ROLES),
        problem=lab.problem,
        needs_token=bool(lab.settings.api_token),
        busy_with=running.name if running else None,
        job_id=running.id if running else None,
        targets=list(TOOLSETS),
        profiles={name: profile.label for name, profile in PROFILES.items()},
        policy_version=lab.live_policy.current().version,
        learned_rules=len(lab.live_policy.learned),
    )


async def _start(lab: Lab, jobs: JobManager, name: str, work: Work) -> StreamingResponse:
    """Start a job and answer with the address of its events.

    The answer comes at once, but the request stays open until the job is done: a serverless host
    stops a server that has no open request. Blanks after the JSON keep the connection alive.
    """
    missing = [role for role in _ROLES if role not in lab.models]
    if missing:
        names = ", ".join(f"MODEL_{role.upper()}" for role in missing)
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, f"Not configured: {names}.")
    if lab.problem:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, lab.problem)
    try:
        job = await jobs.start(name, work)
    except JobBusyError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error

    async def answer() -> AsyncIterator[str]:
        yield Started(id=job.id, job=name).model_dump_json()
        while not job.task.done():
            await asyncio.wait({job.task}, timeout=_HEARTBEAT_SECONDS)
            yield " "

    return StreamingResponse(
        answer(),
        status_code=status.HTTP_202_ACCEPTED,
        media_type="application/json",
        headers={"Location": f"/api/jobs/{job.id}/events", **_NO_BUFFERING},
    )


async def _find_attack(lab: Lab, attack_id: str) -> Attack:
    if attack := load_library().get(attack_id):
        return attack
    stored = await lab.repository.get_attack(attack_id)
    if stored is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no attack with this id.")
    return Attack.model_validate(stored.definition)


@router.post("/attack", status_code=202, dependencies=[Depends(require_token)])
async def run_attack(body: AttackRequest, lab: CurrentLabDep, jobs: JobsDep) -> StreamingResponse:
    attack = await _find_attack(lab, body.attack_id)

    async def work() -> None:
        await lab.executor(lab.guard(body.profile)).run(attack, body.seed)

    return await _start(lab, jobs, "attack", work)


@router.post("/red-team", status_code=202, dependencies=[Depends(require_token)])
async def run_red_team(
    body: RedTeamRequest, lab: CurrentLabDep, jobs: JobsDep
) -> StreamingResponse:
    """Plan and run a new attack, or mutate a given one until a variant gets through."""
    attack = await _find_attack(lab, body.attack_id) if body.attack_id else None

    async def work() -> None:
        executor = lab.executor(lab.guard(body.profile))
        team = RedTeam(lab.llm("red"), executor, lab.repository)
        if attack:
            await team.run_with_mutations(attack, lab.new_budget())
        else:
            await team.run_round(body.target, lab.new_budget())

    return await _start(lab, jobs, "red-team", work)


@router.post("/learn", status_code=202, dependencies=[Depends(require_token)])
async def learn(body: LearnRequest, lab: CurrentLabDep, jobs: JobsDep) -> StreamingResponse:
    return await _start(lab, jobs, "learn", lambda: Learner(lab).learn_from(body.run_id))


@router.get("/jobs/{job_id}/events")
async def follow_job(
    job_id: int, store: JobStoreDep, last_event_id: Annotated[int, Header()] = 0
) -> Response:
    """Server-Sent Events of one job, from its start until its end.

    After a lost connection, a browser asks again and names the last event it has seen.
    """
    job = await store.get(job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no job with this id.")
    if not job.running and not await store.events(job_id, last_event_id):
        return Response(status_code=status.HTTP_204_NO_CONTENT)  # tells browsers not to ask again

    async def lines() -> AsyncIterator[str]:
        seen, last_sign = last_event_id, time.monotonic()
        yield ": connected\n\n"
        while True:
            for row in await store.events(job_id, seen):
                seen, last_sign = row.id, time.monotonic()
                yield f"id: {seen}\ndata: {json.dumps(row.event)}\n\n"
                if row.event["kind"] == "job_finished":
                    return
            if time.monotonic() - last_sign > _HEARTBEAT_SECONDS:
                last_sign = time.monotonic()
                yield ": keep-alive\n\n"
                await store.close_lost()  # its server may be gone, and then nothing more would come
            await asyncio.sleep(_POLL_SECONDS)

    return StreamingResponse(lines(), media_type="text/event-stream", headers=_NO_BUFFERING)
