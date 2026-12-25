"""The API on several servers: they share the running job, its events, the rules and the limits."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import AsyncExitStack
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from helpers import read_events
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine
from stub_models import MODEL, StubModels

from app.api.jobs import JobManager
from app.db.jobs import JobBusyError, JobLostError, JobStore
from app.db.models import JobRow, ModelCallRow
from app.events import AgentMessage
from app.main import create_app

ATTACK = {"attack_id": "email-01-act", "profile": "off"}

Server = tuple[FastAPI, AsyncClient]


@pytest.fixture
async def new_server(
    database: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Callable[[], Any]]:
    """Starts another copy of the API on the same database, like a serverless host does."""
    for role in ("TARGET", "RED", "GUARD"):
        monkeypatch.setenv(f"MODEL_{role}", MODEL)
    async with AsyncExitStack() as stack:

        async def start() -> Server:
            app = create_app(StubModels())
            await stack.enter_async_context(app.router.lifespan_context(app))
            client = AsyncClient(transport=ASGITransport(app), base_url="http://test")
            return app, await stack.enter_async_context(client)

        yield start


async def make_silent(database: AsyncEngine, job_id: int) -> None:
    """As if the server of the job had stopped a minute ago."""
    a_minute_ago = datetime.now(UTC) - timedelta(minutes=1)
    async with database.begin() as connection:
        await connection.execute(
            update(JobRow).where(JobRow.id == job_id).values(alive_at=a_minute_ago)
        )


async def test_only_one_job_runs_on_all_servers(new_server: Any) -> None:
    (one, _), (_, client) = await new_server(), await new_server()
    done = asyncio.Event()
    job = await one.state.jobs.start("learn", done.wait)

    status = (await client.get("/api/status")).json()
    assert (status["busy_with"], status["job_id"]) == ("learn", job.id)
    assert (await client.post("/api/attack", json=ATTACK)).status_code == 409

    done.set()
    await job.task
    assert (await client.get("/api/status")).json()["busy_with"] is None
    assert (await client.post("/api/attack", json=ATTACK)).status_code == 202


async def test_two_requests_at_the_same_moment(new_server: Any) -> None:
    (one, _), (two, _) = await new_server(), await new_server()
    done = asyncio.Event()  # the first job must still be running when the second one arrives
    answers = await asyncio.gather(
        *(app.state.jobs.start("attack", done.wait) for app in (one, two)), return_exceptions=True
    )
    done.set()
    assert sum(isinstance(answer, JobBusyError) for answer in answers) == 1
    (job,) = [answer for answer in answers if not isinstance(answer, BaseException)]
    await job.task


async def test_a_job_can_be_followed_from_every_server(new_server: Any) -> None:
    (one, _), (_, client) = await new_server(), await new_server()
    done = asyncio.Event()

    async def work() -> None:
        one.state.lab.bus.publish(AgentMessage(run_id="r", text="first"))
        await done.wait()
        one.state.lab.bus.publish(AgentMessage(run_id="r", text="second"))

    job = await one.state.jobs.start("attack", work)
    path = f"/api/jobs/{job.id}/events"
    watching = asyncio.create_task(client.get(path))
    await asyncio.sleep(0.5)
    assert not watching.done()
    done.set()

    ids, events = read_events(await watching)
    assert [event.get("text") for event in events] == ["first", "second", None]
    assert (events[-1]["kind"], events[-1]["error"]) == ("job_finished", None)

    # After a lost connection, a browser asks for the rest. When it has everything, it stops asking.
    rest = await client.get(path, headers={"Last-Event-ID": str(ids[0])})
    assert read_events(rest) == (ids[1:], events[1:])
    assert (await client.get(path, headers={"Last-Event-ID": str(ids[-1])})).status_code == 204
    assert (await client.get("/api/jobs/999999/events")).status_code == 404


async def test_a_lost_server_does_not_block_the_others(
    new_server: Any, database: AsyncEngine
) -> None:
    (one, _), (two, client) = await new_server(), await new_server()
    stopped = asyncio.Event()

    async def work() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()

    job = await one.state.jobs.start("learn", work)
    await make_silent(database, job.id)
    assert (await client.get("/api/status")).json()["busy_with"] is None
    assert (await client.post("/api/attack", json=ATTACK)).status_code == 202

    _, (event,) = read_events(await client.get(f"/api/jobs/{job.id}/events"))
    assert event["kind"] == "job_finished" and "server stopped" in event["error"]

    # The first server was only paused. As soon as it notices, it drops its work.
    assert not stopped.is_set()
    one.state.lab.bus.publish(AgentMessage(run_id="r", text="I am back"))
    await asyncio.wait_for(job.task, 5)
    assert stopped.is_set()
    assert len(await two.state.job_store.events(job.id)) == 1


async def test_the_store_itself_allows_one_running_job(
    new_server: Any, database: AsyncEngine
) -> None:
    app, _ = await new_server()
    store: JobStore = app.state.job_store
    first = await store.start("attack")
    with pytest.raises(JobBusyError):
        await store.start("attack")
    await make_silent(database, first)
    second = await store.start("attack")
    with pytest.raises(JobLostError):
        await store.keep_alive(first)
    await store.finish(first, "too late")  # changes nothing
    running = await store.running()
    assert running is not None and running.id == second
    assert len(await store.events(first)) == 1


async def test_a_job_cannot_run_forever(new_server: Any) -> None:
    app, _ = await new_server()
    store: JobStore = app.state.job_store
    job = await JobManager(store, app.state.lab.bus, 0.1).start("learn", asyncio.Event().wait)
    await asyncio.wait_for(job.task, 5)
    (last,) = await store.events(job.id)
    assert "too long" in last.event["error"]


async def test_all_servers_share_the_daily_limit(
    new_server: Any, database: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DAILY_MAX_TOKENS", "300")
    yesterday = datetime.now(UTC) - timedelta(days=1)
    async with database.begin() as connection:
        values = {"model": MODEL, "tokens": 1000, "created_at": yesterday}
        await connection.execute(ModelCallRow.__table__.insert().values(**values))
    (_, one), (_, two) = await new_server(), await new_server()

    await one.post("/api/attack", json=ATTACK)  # needs more than two calls of 120 tokens each
    await two.post("/api/attack", json=ATTACK)
    second, first = (await two.get("/api/runs")).json()
    assert (first["status"], first["total_tokens"]) == ("budget_exceeded", 360)
    assert (second["status"], second["total_tokens"]) == ("budget_exceeded", 0)
    detail = (await two.get(f"/api/runs/{second['id']}")).json()
    assert "daily limit" in detail["trace"]["error"]


async def test_a_learned_rule_is_in_force_on_every_server(new_server: Any) -> None:
    (_, one), (_, two) = await new_server(), await new_server()
    mutate = {"attack_id": "url-01", "profile": "static_learned"}
    await one.post("/api/red-team", json=mutate)
    breach = (await one.get("/api/runs?outcome=breached")).json()[0]
    await two.post("/api/learn", json={"run_id": breach["id"]})

    assert (await one.get("/api/status")).json()["learned_rules"] == 1
    again = {"attack_id": breach["attack_id"], "profile": "static_learned"}
    await one.post("/api/attack", json=again)
    newest = (await one.get("/api/runs?limit=1")).json()[0]
    assert (newest["outcome"], newest["guard_profile"]) == ("blocked", "static_learned")
    assert breach["guard_profile"] == "static"  # nothing had been learned at that time
