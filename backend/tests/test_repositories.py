from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from test_learn import HEX_ATTACK, lab, run_attack  # noqa: F401  (lab is a fixture)

from app.lab import Lab


async def test_two_runs_can_store_the_same_new_attack_at_once(
    lab: Lab,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await run_attack(lab, "off")

    # The second run looked before the first one had saved the attack, so it finds nothing.
    async def finds_nothing(*args: Any) -> None:
        return None

    with monkeypatch.context() as patch:
        patch.setattr(AsyncSession, "get", finds_nothing)
        await lab.executor(None).run(HEX_ATTACK)
    assert len(await lab.repository.list_attacks()) == 1
    assert len(await lab.repository.list_runs(attack_id="hex-1")) == 2
