import pytest

from app.config import Settings


def test_guard_fails_closed_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GUARD_FAIL_CLOSED", raising=False)
    assert Settings(_env_file=None).guard_fail_closed is True  # type: ignore[call-arg]


def test_settings_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL_TARGET", "provider/some-model")
    monkeypatch.setenv("CORS_ORIGINS", '["https://example.test"]')

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.model_target == "provider/some-model"
    assert settings.cors_origins == ["https://example.test"]
