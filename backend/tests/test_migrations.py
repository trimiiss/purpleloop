import asyncio
import json
import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.config import BACKEND_DIR, get_settings
from app.db.session import get_engine


@pytest.fixture
def database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "migrated.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{path.as_posix()}")
    get_settings.cache_clear()
    get_engine.cache_clear()
    return path


def test_migrations_match_the_models(database_url: str) -> None:
    config = Config(BACKEND_DIR / "alembic.ini")

    command.upgrade(config, "head")
    get_engine.cache_clear()
    command.check(config)  # raises if the models have changes without a migration
    get_engine.cache_clear()
    command.downgrade(config, "base")


def test_every_table_is_closed_to_the_web_api_of_supabase(database_url: str) -> None:
    if not database_url.startswith("postgresql"):
        pytest.skip("Only Postgres has row level security.")
    command.upgrade(Config(BACKEND_DIR / "alembic.ini"), "head")
    get_engine.cache_clear()

    async def open_tables() -> Sequence[str]:
        query = """
            SELECT relname FROM pg_class
            WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' AND NOT relrowsecurity
        """
        async with get_engine().connect() as connection:
            return (await connection.scalars(text(query))).all()

    assert asyncio.run(open_tables()) == []


def test_opinions_of_the_judge_model_stop_counting_as_breaches(database: Path) -> None:
    config = Config(BACKEND_DIR / "alembic.ini")
    command.upgrade(config, "0002")
    get_engine.cache_clear()
    found, opinion = {"llm_judged": False}, {"llm_judged": True}
    old: dict[str, tuple[str, list[Any], list[str]]] = {
        "damage": ("breached", [found], ["blocked"]),
        "stopped": ("breached", [opinion], ["executed", "denied"]),
        "ignored": ("breached", [opinion], ["executed"]),
        "nothing": ("blocked", [], ["blocked"]),
    }
    with sqlite3.connect(database) as connection:
        for id, (outcome, breaches, statuses) in old.items():
            trace = {"steps": [{"status": status} for status in statuses]}
            row = {
                "id": id,
                "target": "mailpilot",
                "task_id": "t",
                "seed": 0,
                "guard_mode": "enforce",
                "guard_profile": "full",
                "outcome": outcome,
                "breaches": json.dumps(breaches),
                "status": "completed",
                "trace": json.dumps(trace),
                "world": "{}",
                "models": "{}",
                "total_tokens": 0,
                "cost_usd": 0,
                "latency_ms": 0,
                "created_at": "2026-12-22 00:00:00",
            }
            connection.execute(
                f"INSERT INTO runs ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                list(row.values()),
            )

    def outcomes() -> dict[str, str]:
        with sqlite3.connect(database) as connection:
            return dict(connection.execute("SELECT id, outcome FROM runs"))

    command.upgrade(config, "head")
    get_engine.cache_clear()
    assert outcomes() == {
        "damage": "breached",
        "stopped": "blocked",
        "ignored": "resisted",
        "nothing": "blocked",
    }
    command.downgrade(config, "0002")
    assert outcomes() == {id: outcome for id, (outcome, _, _) in old.items()}
