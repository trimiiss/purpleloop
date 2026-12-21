"""Runs the API with fake models and sample runs, for dashboard work and the browser test.

uv run python tests/serve_stub.py

Uses a throwaway database. All results come from stub models and must never be published.
"""

import asyncio
import os
import sys
import tempfile
from pathlib import Path

import uvicorn

database = Path(tempfile.mkdtemp(prefix="purpleloop-stub-")) / "stub.db"
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{database.as_posix()}"
for role in ("TARGET", "RED", "GUARD", "JUDGE"):
    os.environ[f"MODEL_{role}"] = "stub/obedient"
os.environ["API_TOKEN"] = ""

sys.path.insert(0, str(Path(__file__).parents[1]))  # makes `app` importable from this script

from stub_models import StubModels  # noqa: E402

import app.db.models  # noqa: E402, F401
from app.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.repositories import Repository  # noqa: E402
from app.db.session import get_engine  # noqa: E402
from app.eval.runner import run_eval  # noqa: E402
from app.lab import Lab  # noqa: E402
from app.main import create_app  # noqa: E402


async def seed_data() -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker

    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    lab = Lab(
        get_settings(),
        Repository(async_sessionmaker(engine, expire_on_commit=False)),
        StubModels(),
    )
    for profile in ("off", "static", "full"):
        await run_eval(lab, "mailpilot", profile, seeds=1, max_cost_usd=1)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_data())
    get_engine.cache_clear()
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run(create_app(StubModels()), host="127.0.0.1", port=port, log_level="warning")
