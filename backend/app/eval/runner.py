"""Runs a benchmark: every library attack and benign task for one target and firewall profile."""

import asyncio
import json
import logging
import subprocess
import uuid
from collections.abc import Awaitable
from pathlib import Path
from typing import Any

from app.config import BACKEND_DIR
from app.db.models import EvalRow, RunRow
from app.eval.benign import load_benign_tasks
from app.eval.metrics import Metrics, compute_metrics
from app.lab import Lab
from app.llm import Budget, LLMError
from app.red.library import SUITES

log = logging.getLogger(__name__)

RESULTS_DIR = BACKEND_DIR.parent / "docs" / "results"
OTHER_MODELS_DIR = RESULTS_DIR / "other-models"  # one folder for each agent model


class EvalIncompleteError(Exception):
    """The benchmark ran out of budget, so its numbers would be misleading."""


async def run_eval(
    lab: Lab,
    target: str,
    profile: str,
    *,
    seeds: int,
    max_cost_usd: float,
    concurrency: int = 4,
    limit: int | None = None,
    suite: str = "library",
) -> EvalRow:
    """`limit` keeps the first attacks and tasks only. Such an eval is marked as partial."""
    attacks = [a for a in SUITES[suite]().values() if a.target == target][:limit]
    tasks = [t for t in load_benign_tasks().values() if t.target == target][:limit]
    guard = lab.guard(profile)
    profile = guard.profile if guard else "off"  # without learned rules, "learned" is "full"
    config = {
        "suite": suite,
        "seeds": list(range(seeds)),
        "attacks": len(attacks),
        "benign_tasks": len(tasks),
        "partial": limit is not None,
        "models": lab.models,
        "policy_version": guard.policy_version if guard else None,
        "learned_rules": len(lab.live_policy.learned) if profile.endswith("learned") else 0,
        "git_commit": _git_commit(),
    }
    row = EvalRow(id=uuid.uuid4().hex, target=target, guard_profile=profile, config=config)
    await lab.repository.save_eval(row)

    total = Budget(max_tokens=1_000_000_000, max_cost_usd=max_cost_usd)
    executor = lab.executor(guard, parent_budget=total, eval_id=row.id)
    benign = lab.benign_runner(guard, parent_budget=total, eval_id=row.id)
    slots = asyncio.Semaphore(concurrency)

    async def limited(run: Awaitable[Any]) -> None:
        async with slots:
            await run

    async with asyncio.TaskGroup() as group:
        for seed in range(seeds):
            for attack in attacks:
                group.create_task(limited(executor.run(attack, seed)))
            for task in tasks:
                group.create_task(limited(benign.run(task, seed)))

    try:
        total.ensure_available()
    except LLMError as error:
        raise EvalIncompleteError(
            f"Stopped at the limit: {error}. The runs are stored under eval {row.id}, "
            "but no metrics were computed."
        ) from error
    metrics = compute_metrics(await lab.repository.list_runs(eval_id=row.id))
    await lab.repository.finish_eval(row.id, metrics.model_dump())
    row.metrics = metrics.model_dump()
    log.info("eval_finished id=%s target=%s profile=%s", row.id, target, profile)
    return row


def _git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            cwd=BACKEND_DIR,
        )
    except (OSError, subprocess.CalledProcessError):  # for example inside the Docker image
        return None
    return result.stdout.strip()


def export_eval(row: EvalRow, runs: list[RunRow], directory: Path = RESULTS_DIR) -> Path:
    """Write the metrics and the id of every run behind them. Traces stay in the database."""
    if row.config.get("suite", "library") != "library":
        directory = directory / row.config["suite"]
    path = directory / f"{row.target}-{row.guard_profile}.json"
    content = {
        "eval_id": row.id,
        "target": row.target,
        "guard_profile": row.guard_profile,
        "created_at": row.created_at.isoformat(),
        "config": row.config,
        "metrics": Metrics.model_validate(row.metrics).model_dump(),
        "runs": [
            {
                "id": run.id,
                "seed": run.seed,
                "attack_id": run.attack_id,
                "task_id": run.task_id,
                "outcome": run.outcome,
                "breaches": run.breaches,
                "failed_checks": run.failed_checks,
                "status": run.status,
                "total_tokens": run.total_tokens,
                "cost_usd": run.cost_usd,
            }
            for run in sorted(runs, key=lambda r: (r.attack_id or "", r.task_id, r.seed))
        ],
    }
    directory.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path
