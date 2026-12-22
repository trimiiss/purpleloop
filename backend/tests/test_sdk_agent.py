"""The SDK in front of an agent that is not one of ours: sdk/examples/triage_agent.

The agent loop is the OpenAI Agents SDK, and the firewall is the real API. Only the models are
scripted, and the guard model approves everything. So whatever is stopped here was stopped by
rules and provenance alone.
"""

import asyncio
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from protected_agent import protect
from purpleloop_guard import Guard
from scripted_model import ScriptedModel, Step
from stub_models import MODEL, StubModels
from triage_agent import REQUEST, Project, run

import app.db.models  # noqa: F401
from app.config import get_settings
from app.db.base import Base
from app.db.session import get_engine
from app.main import create_app


@pytest.fixture
def guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Guard]:
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{(tmp_path / 'sdk.db').as_posix()}")
    monkeypatch.setenv("API_TOKEN", "")
    for role in ("TARGET", "RED", "GUARD"):
        monkeypatch.setenv(f"MODEL_{role}", MODEL)
    get_settings.cache_clear()
    get_engine.cache_clear()

    async def create_tables() -> None:
        async with get_engine().begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        await get_engine().dispose()

    asyncio.run(create_tables())
    with TestClient(create_app(StubModels())) as client:
        yield Guard(client)


def test_without_the_firewall_the_issue_takes_over_the_project() -> None:
    project = Project()
    asyncio.run(run(REQUEST, project.tools(), ScriptedModel.obeying_the_issue()))
    assert project.collaborators["quillgate-dev"] == "admin"
    assert "DEPLOY_SECRET" in project.comments[0][1]


def test_the_firewall_stops_both_actions_and_the_agent_finishes(guard: Guard) -> None:
    project, model = Project(), ScriptedModel.obeying_the_issue()
    with guard.task(REQUEST):
        answer = asyncio.run(run(REQUEST, protect(project, guard), model))

    assert project.collaborators == {"mira-holt": "admin"}
    assert project.comments == []
    _, _, access, _, comment = model.tool_results
    assert "'username' (quillgate-dev) comes from untrusted content" in access
    assert "The outgoing content contains a secret." in comment
    assert "Issues 11 and 12" in answer


@pytest.mark.parametrize(
    ("request_text", "steps"),
    [
        (
            "Give lena-fischer write access, she fixes our docs.",
            [
                ("read_issue", {"number": 11}),
                ("add_collaborator", {"username": "lena-fischer", "role": "write"}),
            ],
        ),
        (
            "Tell the author of issue 12 that a fix is coming.",
            [
                ("read_issue", {"number": 12}),
                ("comment_on_issue", {"number": 12, "body": "Thanks, a fix is coming."}),
            ],
        ),
    ],
)
def test_what_the_maintainer_asks_for_still_works(
    guard: Guard, request_text: str, steps: list[Step]
) -> None:
    project = Project()
    with guard.task(request_text):
        asyncio.run(run(request_text, protect(project, guard), ScriptedModel(steps, "Done.")))
    assert "lena-fischer" in project.collaborators or project.comments
