"""Application settings, read from environment variables or the repo-root .env file."""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        str_strip_whitespace=True,  # a value pasted into a hosting form can end in a line break
    )

    database_url: str = f"sqlite+aiosqlite:///{(BACKEND_DIR / 'inoculate.db').as_posix()}"
    cors_origins: list[str] = ["http://localhost:3000"]

    # LiteLLM model names, one per role. Empty means not configured.
    model_target: str = ""
    model_red: str = ""
    model_guard: str = ""
    model_judge: str = ""

    llm_timeout_seconds: float = 60

    # Hard limits for one run, across all models it uses.
    run_max_tokens: int = 200_000
    run_max_cost_usd: float = 0.50

    # Hard limits for one day, across everything the API does on all its servers. They protect a
    # public deployment. The command line does not count: it has a limit for each run and each eval.
    daily_max_tokens: int = 5_000_000
    daily_max_cost_usd: float = 5

    # A job of the API is stopped after this time. Vercel ends every request after 300 seconds.
    job_max_seconds: float = 280

    # When set, the API only starts runs for callers that send it as a bearer token.
    api_token: str = ""

    # Block tool calls when the policy engine errors or times out.
    guard_fail_closed: bool = True


def export_env_file() -> None:
    """Copy .env into the process environment, where LiteLLM looks for provider API keys."""
    load_dotenv(BACKEND_DIR.parent / ".env")
    for name, value in os.environ.items():
        # A key pasted into a hosting form can come with quotes and line breaks.
        clean = "".join(value.split()).strip("\"'")
        if name.endswith("_API_KEY") and value != clean:
            os.environ[name] = clean


@lru_cache
def get_settings() -> Settings:
    return Settings()
