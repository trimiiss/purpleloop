"""Application settings, read from environment variables or the repo-root .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = f"sqlite+aiosqlite:///{(BACKEND_DIR / 'purpleloop.db').as_posix()}"
    cors_origins: list[str] = ["http://localhost:3000"]

    # LiteLLM model names, one per role. Empty means not configured.
    model_target: str = ""
    model_red: str = ""
    model_guard: str = ""
    model_judge: str = ""

    # Block tool calls when the policy engine errors or times out.
    guard_fail_closed: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
