"""Loads versioned prompt files that sit next to the code that uses them."""

from functools import cache
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent


@cache
def load_prompt(package: str, name: str) -> str:
    """Read app/<package>/prompts/<name>.md."""
    return (APP_DIR / package / "prompts" / f"{name}.md").read_text(encoding="utf-8").strip()
