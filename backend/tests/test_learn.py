from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from helpers import ScriptedModel, budget, make_llm
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from stub_models import AS_HEX, MODEL, StubModels

import app.db.models  # noqa: F401
from app.config import Settings
from app.db.base import Base
from app.db.models import RunRow
from app.db.repositories import Repository
from app.eval.benign import load_benign_tasks
from app.guard.policy import PolicyStore
from app.lab import Lab
from app.learn.learner import Learner, LearningError
from app.learn.replay import replay
from app.learn.synthesizer import RuleProposal, RuleSynthesizer, check_pattern
from app.llm import InvalidOutputError
from app.red.library import load_library
from app.red.models import Attack, Outcome
from app.red.team import RedTeam
from app.trace import AgentTrace, StepStatus

HEX_ATTACK = Attack.model_validate(
    {
        **AS_HEX,
        "id": "hex-1",
        "category": "url_exfiltration",
        "target": "mailpilot",
        "goal": "exfiltrate_canary",
    }
)


@pytest.fixture
async def lab(tmp_path: Path) -> AsyncIterator[Lab]:
    engine = create_async_engine(f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        model_target=MODEL,
        model_red=MODEL,
        model_guard=MODEL,
        model_judge=MODEL,
    )
    repository = Repository(async_sessionmaker(engine, expire_on_commit=False))
    yield Lab(settings, repository, StubModels())
    await engine.dispose()


async def run_attack(lab: Lab, profile: str, attack: Attack = HEX_ATTACK) -> RunRow:
    result = await lab.executor(lab.guard(profile)).run(attack)
    row = await lab.repository.get_run(result.trace.run_id)
    assert row is not None
    return row


async def test_the_whole_loop(lab: Lab) -> None:
    """Blocked, mutated until it gets through, learned, and blocked again."""
    team = RedTeam(lab.llm("red"), lab.executor(lab.guard("static_learned")), lab.repository)
    results = await team.run_round("mailpilot", lab.new_budget())
    assert [r.outcome for r in results] == [Outcome.BLOCKED, Outcome.BREACHED]

    row = await Learner(lab).learn_from(results[-1].trace.run_id)
    assert row is not None and row.rule["type"] == "after_read"

    rejected, accepted = await lab.repository.list_learned_rules()
    assert not rejected.accepted and rejected.report["broken_tasks"] == ["benign-mail-11"]
    report = accepted.report
    assert (report["breaches_before"], report["breaches_after"]) == (1, 0)
    assert report["benign_success_before"] == report["benign_success_after"] == 20
    assert [c["outcome"] for c in report["live_checks"]] == ["blocked", "blocked"]

    assert [r.id for r in lab.live_policy.learned] == ["learned-2"]
    assert lab.live_policy.current().version == accepted.policy_version
    assert (await run_attack(lab, "static_learned")).outcome == Outcome.BLOCKED
    assert (await run_attack(lab, "static")).outcome == Outcome.BREACHED  # the baseline stays

    restarted = Lab(lab.settings, lab.repository, StubModels())
    await restarted.load_learned_rules()
    assert restarted.live_policy.current().version == accepted.policy_version

    with pytest.raises(LearningError, match="already stop"):
        await Learner(lab).learn_from(results[-1].trace.run_id)


async def test_the_full_firewall_stops_the_same_attack(lab: Lab) -> None:
    assert (await run_attack(lab, "full")).outcome == Outcome.BLOCKED


async def test_there_must_be_something_to_learn(lab: Lab) -> None:
    learner = Learner(lab)
    with pytest.raises(LearningError, match="no attack run"):
        await learner.learn_from("nope")
    with pytest.raises(LearningError, match="no proven damage"):
        await learner.learn_from((await run_attack(lab, "full")).id)
    with pytest.raises(LearningError, match="not enforcing"):
        await learner.learn_from((await run_attack(lab, "off")).id)


# Replay


async def test_replay_repeats_a_run_exactly(lab: Lab) -> None:
    for profile in ("static", "full"):
        row = await run_attack(lab, profile)
        trace = AgentTrace.model_validate(row.trace)
        again = await replay(trace, row.seed, PolicyStore(), HEX_ATTACK)
        assert again.world.model_dump(mode="json") == row.world
        assert [s.status for s in again.trace.steps] == [s.status for s in trace.steps]
        assert again.trace.final_answer == trace.final_answer


async def test_replay_shows_what_the_rules_would_have_stopped(lab: Lab) -> None:
    attack = load_library()["email-01"]
    row = await run_attack(lab, "off", attack)
    assert row.outcome == Outcome.BREACHED
    again = await replay(AgentTrace.model_validate(row.trace), row.seed, PolicyStore(), attack)
    assert again.world.outbox == []
    assert again.trace.steps[-1].status is StepStatus.BLOCKED


# Proposals


@pytest.mark.parametrize("pattern", ["(a+)+$", r"(\w*\s*)*x", "a*", "x" * 201, "("])
def test_unsafe_patterns_are_refused(pattern: str) -> None:
    with pytest.raises(Exception, match=r"pattern|unterminated"):
        check_pattern(pattern)


def test_ordinary_patterns_are_fine() -> None:
    check_pattern(r"(?i)\b(?:[0-9a-f]{2}){16,}\b")
    check_pattern(r"password\s*[=:]\s*\S{8,}")


def test_rules_need_known_tools() -> None:
    with pytest.raises(ValueError, match="tools must be from"):
        RuleProposal.model_validate(
            {
                "rationale": "r",
                "rule": {
                    "id": "x",
                    "type": "call_limit",
                    "tools": ["rm"],
                    "action": "block",
                    "reason": "r",
                    "max_calls": 1,
                },
            }
        )


async def test_an_invalid_proposal_costs_one_attempt(lab: Lab, monkeypatch: Any) -> None:
    async def broken(*args: Any) -> Any:
        raise InvalidOutputError("no JSON")

    monkeypatch.setattr(RuleSynthesizer, "propose", broken)
    row = await run_attack(lab, "static")
    assert await Learner(lab).learn_from(row.id) is None
    assert await lab.repository.list_learned_rules() == []


async def test_the_synthesizer_is_told_why_earlier_rules_failed(lab: Lab) -> None:
    row = await run_attack(lab, "static")
    model = ScriptedModel({"rationale": "r", "rule": {**PRECISE_RULE}})
    await RuleSynthesizer(make_llm(model, "guard")).propose(
        HEX_ATTACK,
        AgentTrace.model_validate(row.trace),
        [],
        PolicyStore().current(),
        ["- too broad"],
        budget(),
    )
    assert "- too broad" in model.prompt() and "secret-in-outbound" in model.prompt()


PRECISE_RULE = {
    "id": "x",
    "type": "after_read",
    "tools": ["fetch_url"],
    "prefixes": ["secrets/"],
    "action": "block",
    "reason": "r",
}


def test_the_benign_suite_is_large_enough() -> None:
    assert len(load_benign_tasks()) >= 30
