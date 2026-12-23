"""Database tables."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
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


class EvalRow(Base):
    """One benchmark: a target and a firewall profile against all attacks and benign tasks."""

    __tablename__ = "evals"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    target: Mapped[str] = mapped_column(String(32))
    guard_profile: Mapped[str] = mapped_column(String(16))
    config: Mapped[dict[str, Any]] = mapped_column(JSON)
    metrics: Mapped[dict[str, Any] | None] = mapped_column(JSON)  # set once it has finished
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class JobRow(Base):
    """A job behind one of the buttons. Every server sees it, whichever server does the work."""

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(16))
    # True while the job runs, and NULL afterwards. It is unique, so the database itself makes sure
    # that only one job runs at a time.
    running: Mapped[bool | None] = mapped_column(Boolean, index=True, unique=True)
    error: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    alive_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class JobEventRow(Base):
    """Something that happened in a job. The dashboard follows these rows to show it live."""

    __tablename__ = "job_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), index=True)
    event: Mapped[dict[str, Any]] = mapped_column(JSON)


class LearnedRuleRow(Base):
    """A rule the learning loop proposed, with the evidence for accepting or rejecting it."""

    __tablename__ = "learned_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    accepted: Mapped[bool] = mapped_column(Boolean, index=True)
    rule: Mapped[dict[str, Any]] = mapped_column(JSON)
    rationale: Mapped[str] = mapped_column(Text)
    report: Mapped[dict[str, Any]] = mapped_column(JSON)
    policy_version: Mapped[str] = mapped_column(String(32))  # the policy that includes the rule
    attack_id: Mapped[str] = mapped_column(ForeignKey("attacks.id"))
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))  # the run that got through
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class ModelCallRow(Base):
    """What one model call has used. The daily limit adds these up."""

    __tablename__ = "model_calls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model: Mapped[str] = mapped_column(String(128))
    tokens: Mapped[int] = mapped_column(Integer)
    cost_usd: Mapped[float | None] = mapped_column(Float)  # NULL when the model has no known price
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)


class RunRow(Base):
    """One execution of a target agent, with its full trace as evidence."""

    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    target: Mapped[str] = mapped_column(String(32))
    seed: Mapped[int] = mapped_column(Integer)
    guard_mode: Mapped[str] = mapped_column(String(16))  # "off", "enforce" or "monitor"
    guard_level: Mapped[str | None] = mapped_column(String(16))
    guard_profile: Mapped[str] = mapped_column(String(16), index=True)  # see app.lab.PROFILES
    policy_version: Mapped[str | None] = mapped_column(String(32))
    models: Mapped[dict[str, str]] = mapped_column(JSON)  # role -> model name
    task_id: Mapped[str] = mapped_column(String(64), index=True)
    attack_id: Mapped[str | None] = mapped_column(ForeignKey("attacks.id"), index=True)
    outcome: Mapped[str | None] = mapped_column(String(16))  # set for attack runs
    breaches: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    failed_checks: Mapped[list[str] | None] = mapped_column(JSON)  # set for benign runs
    eval_id: Mapped[str | None] = mapped_column(ForeignKey("evals.id"), index=True)
    status: Mapped[str] = mapped_column(String(16))
    trace: Mapped[dict[str, Any]] = mapped_column(JSON)
    world: Mapped[dict[str, Any]] = mapped_column(JSON)  # sandbox state after the run
    total_tokens: Mapped[int] = mapped_column(Integer)
    cost_usd: Mapped[float] = mapped_column(Float)
    latency_ms: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
