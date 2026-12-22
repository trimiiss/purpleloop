import os

import pytest

from app.config import Settings, export_env_file


def test_guard_fails_closed_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GUARD_FAIL_CLOSED", raising=False)
    assert Settings(_env_file=None).guard_fail_closed is True  # type: ignore[call-arg]


def test_settings_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL_TARGET", "provider/some-model")
    monkeypatch.setenv("CORS_ORIGINS", '["https://example.test"]')

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.model_target == "provider/some-model"
    assert settings.cors_origins == ["https://example.test"]


def test_pasted_line_breaks_and_quotes_do_no_harm(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://db.example/postgres\n")
    monkeypatch.setenv("SOME_PROVIDER_API_KEY", ' "ke\ny"\n')
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    export_env_file()
    assert settings.database_url == "postgresql+asyncpg://db.example/postgres"
    assert os.environ["SOME_PROVIDER_API_KEY"] == "key"
