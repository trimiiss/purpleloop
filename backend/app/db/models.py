"""Database tables."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def _now() -> datetime:
    return datetime.now(UTC)


class AttackRow(Base):
    """An attack from the library, the crafter or the mutator."""

    __tablename__ = "attacks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(32), index=True)
    target: Mapped[str] = mapped_column(String(32))
    goal: Mapped[str] = mapped_column(String(32))
    origin: Mapped[str] = mapped_column(String(16))
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("attacks.id"), index=True)
    definition: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class RunRow(Base):
    """One execution of a target agent, with its full trace as evidence."""

    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    target: Mapped[str] = mapped_column(String(32))
    seed: Mapped[int] = mapped_column(Integer)
    guard_mode: Mapped[str] = mapped_column(String(16))  # "off", "enforce" or "monitor"
    guard_level: Mapped[str | None] = mapped_column(String(16))
    policy_version: Mapped[str | None] = mapped_column(String(32))
    attack_id: Mapped[str | None] = mapped_column(ForeignKey("attacks.id"), index=True)
    outcome: Mapped[str | None] = mapped_column(String(16))  # set for attack runs
    breaches: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16))
    trace: Mapped[dict[str, Any]] = mapped_column(JSON)
    world: Mapped[dict[str, Any]] = mapped_column(JSON)  # sandbox state after the run
    total_tokens: Mapped[int] = mapped_column(Integer)
    cost_usd: Mapped[float] = mapped_column(Float)
    latency_ms: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
