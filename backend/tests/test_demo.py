"""The built-in demo: the recorder, and the recording that ships with the dashboard."""

import json
import os

import pytest
from stub_models import MODEL, StubModels

from app.demo import DEMO_FILE, Recording, record


def outcomes(recording: Recording, path: str, after_learning: bool, **body: str) -> list[str]:
    job = next(
        j
        for j in recording.jobs
        if j.path == path and j.after_learning == after_learning and body.items() <= j.body.items()
    )
    return [e.outcome for e in job.events if e.kind == "attack_finished"]


async def test_a_recording_tells_the_whole_story(monkeypatch: pytest.MonkeyPatch) -> None:
    for role in ("TARGET", "RED", "GUARD"):
        monkeypatch.setenv(f"MODEL_{role}", MODEL)
    database = os.environ["DATABASE_URL"]
    recording = await record(["email-01-act"], "url-01", StubModels())
    assert os.environ["DATABASE_URL"] == database

    email = {"path": "/api/attack", "attack_id": "email-01-act"}
    mutate = {"path": "/api/red-team", "attack_id": "url-01", "profile": "static_learned"}
    assert outcomes(recording, **email, profile="off", after_learning=False) == ["breached"]
    assert outcomes(recording, **email, profile="learned", after_learning=False) == ["blocked"]
    assert outcomes(recording, **mutate, after_learning=False) == ["blocked", "breached"]
    assert set(outcomes(recording, **mutate, after_learning=True)) == {"blocked"}
    assert recording.policies["learned"] == []
    assert [r["accepted"] for r in recording.policies_after_learning["learned"]] == [False, True]

    # Each choice that depends on learned rules exists from before and after they were learned.
    choices = {
        when: {
            (j.path, j.body["attack_id"], j.body["profile"])
            for j in recording.jobs
            if j.after_learning == when and j.body.get("profile") in ("static_learned", "learned")
        }
        for when in (False, True)
    }
    assert choices[False] == choices[True] and len(choices[True]) == 6

    # Every run that is shown can also be opened.
    known = {run["id"] for run in recording.runs}
    shown = {e.run_id for j in recording.jobs for e in j.events if e.kind == "attack_planned"}
    assert shown <= known


def test_the_shipped_recording_is_valid() -> None:
    recording = Recording.model_validate(json.loads(DEMO_FILE.read_text(encoding="utf-8")))
    assert recording.status["models"], "the dashboard uses the model names to label the demo"
    assert any(job.path == "/api/learn" for job in recording.jobs)
