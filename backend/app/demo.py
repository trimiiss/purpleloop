"""Records a session of the lab, so that the dashboard can play it without a backend.

The recorder presses the same buttons as a visitor: it calls the real API in this process and
keeps every answer and event. Nothing in a recording is written by hand. It works in a throwaway
database, so it starts without learned rules and leaves the real data alone.
"""

import asyncio
import json
import os
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, TypeAdapter

import app.db.models  # noqa: F401  (registers the tables)
from app.config import BACKEND_DIR, get_settings
from app.db.base import Base
from app.db.session import get_engine
from app.events import Event
from app.llm import Transport

DEMO_FILE = BACKEND_DIR.parent / "frontend" / "public" / "demo.json"

GUARDED = ("static_learned", "learned")

_EVENTS: TypeAdapter[list[Event]] = TypeAdapter(list[Event])


class Job(BaseModel):
    """One press of a button, with everything that happened because of it."""

    path: str
    body: dict[str, Any]
    after_learning: bool
    events: list[Event]


class Recording(BaseModel):
    recorded_at: datetime
    status: dict[str, Any]
    attacks: list[dict[str, Any]]
    policies: dict[str, Any]
    policies_after_learning: dict[str, Any]
    jobs: list[Job]
    runs: list[dict[str, Any]]  # newest first, like the API


class RecordingError(Exception):
    """The session could not be recorded. The message is shown to the user."""


class _Recorder:
    def __init__(self, client: AsyncClient) -> None:
        self._client = client
        self.jobs: list[Job] = []
        self.after_learning = False

    async def get(self, path: str) -> Any:
        response = await self._client.get(path)
        response.raise_for_status()
        return response.json()

    async def press(self, path: str, body: dict[str, Any]) -> Job:
        """Start a job and wait until it has finished."""
        print(f"{path} {body}", flush=True)
        started = await self._client.post(path, json=body)  # is open until the job has finished
        if started.is_error:
            raise RecordingError(f"{path} answered {started.status_code}: {started.text}")
        stream = await self._client.get(started.headers["Location"])
        found = [line[6:] for line in stream.text.splitlines() if line.startswith("data: ")]
        events = _EVENTS.validate_python([json.loads(event) for event in found])
        last = events[-1]
        if last.kind == "job_finished" and last.error:
            raise RecordingError(last.error)
        job = Job(path=path, body=body, after_learning=self.after_learning, events=events)
        self.jobs.append(job)
        return job


def _breached_run(job: Job) -> str | None:
    return next(
        (e.run_id for e in job.events if e.kind == "attack_finished" and e.outcome == "breached"),
        None,
    )


async def record(
    attack_ids: list[str], mutate_id: str, transport: Transport | None = None
) -> Recording:
    """Play every attack with every firewall setting, before and after the learning loop.

    The red team also mutates one of them. If a version gets past the firewall, the learning loop
    learns from it. If none does, the recording simply has no learning in it.
    """
    attack_ids = list(dict.fromkeys([*attack_ids, mutate_id]))
    async with _throwaway_app(transport) as app:
        token = app.state.lab.settings.api_token
        async with AsyncClient(
            transport=ASGITransport(app),
            base_url="http://recorder",
            headers={"Authorization": f"Bearer {token}"} if token else {},
        ) as client:
            recorder = _Recorder(client)
            policies = await recorder.get("/api/policies")
            for attack_id in attack_ids:
                await recorder.press("/api/attack", {"attack_id": attack_id, "profile": "off"})

            breach = await _play_guarded(recorder, attack_ids, mutate_id)
            if breach:
                await recorder.press("/api/learn", {"run_id": breach})
                recorder.after_learning = True
                await _play_guarded(recorder, attack_ids, mutate_id)

            summaries = await recorder.get("/api/runs?limit=500")
            return Recording(
                recorded_at=datetime.now(UTC),
                status={**await recorder.get("/api/status"), "needs_token": False},
                attacks=await recorder.get("/api/attacks"),
                policies=policies,
                policies_after_learning=await recorder.get("/api/policies"),
                jobs=recorder.jobs,
                runs=[await _run_detail(recorder, run["id"]) for run in summaries],
            )


async def _play_guarded(recorder: _Recorder, attack_ids: list[str], mutate_id: str) -> str | None:
    """Returns an attack or mutation that got past the firewall."""
    for attack_id in attack_ids:
        for profile in GUARDED:
            await recorder.press("/api/attack", {"attack_id": attack_id, "profile": profile})
    breach = None
    for profile in GUARDED:
        body = {"attack_id": mutate_id, "profile": profile}
        job = await recorder.press("/api/red-team", body)
        breach = _breached_run(job) or breach  # the strongest firewall comes last
    return breach


async def _run_detail(recorder: _Recorder, run_id: str) -> dict[str, Any]:
    detail: dict[str, Any] = await recorder.get(f"/api/runs/{run_id}")
    del detail["trace"]["messages"]  # large, and the dashboard shows the steps instead
    return detail


@asynccontextmanager
async def _throwaway_app(transport: Transport | None) -> AsyncIterator[FastAPI]:
    from app.main import create_app  # here, because it reads the settings when imported

    previous = os.environ.get("DATABASE_URL")
    with tempfile.TemporaryDirectory(prefix="inoculate-demo-", ignore_cleanup_errors=True) as tmp:
        os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{(Path(tmp) / 'demo.db').as_posix()}"
        get_settings.cache_clear()
        get_engine.cache_clear()
        try:
            async with get_engine().begin() as connection:
                await connection.run_sync(Base.metadata.create_all)
            app = create_app(transport)
            async with app.router.lifespan_context(app):
                yield app
        finally:
            await get_engine().dispose()
            if previous is None:
                del os.environ["DATABASE_URL"]
            else:
                os.environ["DATABASE_URL"] = previous
            get_settings.cache_clear()
            get_engine.cache_clear()


def write(recording: Recording, path: Path = DEMO_FILE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(recording.model_dump_json(), encoding="utf-8", newline="\n")
    return path


def record_to_file(
    attack_ids: list[str], mutate_id: str, transport: Transport | None = None
) -> Path:
    return write(asyncio.run(record(attack_ids, mutate_id, transport)))
