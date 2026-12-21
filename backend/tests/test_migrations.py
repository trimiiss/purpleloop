from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.config import BACKEND_DIR, get_settings
from app.db.session import get_engine


def test_migrations_match_the_models(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = (tmp_path / "migrated.db").as_posix()
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{path}")
    get_settings.cache_clear()
    get_engine.cache_clear()
    config = Config(BACKEND_DIR / "alembic.ini")

    command.upgrade(config, "head")
    get_engine.cache_clear()
    command.check(config)  # raises if the models have changes without a migration
    get_engine.cache_clear()
    command.downgrade(config, "base")
