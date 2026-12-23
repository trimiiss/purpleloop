import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine

import app.db.models  # noqa: F401  (registers the tables)
from app.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_engine


@pytest.fixture(autouse=True)
def isolated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep tests off the developer's .env file, and so off the real database and models."""
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    get_settings.cache_clear()
    get_engine.cache_clear()


@pytest.fixture
def database_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """A new SQLite file, or the Postgres server in TEST_DATABASE_URL. Without any tables."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url and make_url(url).host not in ("localhost", "127.0.0.1"):
        pytest.exit("TEST_DATABASE_URL must be on this computer, because the tests empty it.")
    url = url or f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    get_engine.cache_clear()
    if not url.startswith("sqlite"):
        asyncio.run(remove_everything())
    return url


async def remove_everything() -> None:
    async with get_engine().begin() as connection:
        await connection.execute(text("DROP SCHEMA public CASCADE"))
        await connection.execute(text("CREATE SCHEMA public"))
    await get_engine().dispose()


@pytest.fixture
async def database(database_url: str) -> AsyncIterator[AsyncEngine]:
    """The same with all tables. The API and the test share one engine."""
    engine = get_engine()
    get_settings.cache_clear()  # tests change other settings before they start the API
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()
