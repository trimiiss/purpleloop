"""Command line for running attacks against the demo agents.

python -m app.cli list
python -m app.cli attack email-01 --guard off
python -m app.cli red-team mailpilot --guard full

The last two call the models set in .env and cost money. Budgets limit the cost of each run.
"""

import argparse
import asyncio
import logging

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import Settings, export_env_file, get_settings
from app.db.repositories import Repository
from app.db.session import get_engine
from app.guard.guard import Guard, GuardLevel, GuardMode
from app.guard.policy import PolicyStore
from app.llm import LLM, Budget, LLMError
from app.red.executor import AttackResult, Executor
from app.red.library import load_library
from app.red.team import RedTeam
from app.targets.registry import TOOLSETS, build_target


def build_guard(settings: Settings, level: str, monitor: bool) -> Guard | None:
    if level == "off":
        return None
    return Guard(
        PolicyStore(),
        level=GuardLevel(level),
        mode=GuardMode.MONITOR if monitor else GuardMode.ENFORCE,
        llm=_llm("guard", settings.model_guard, settings) if level == "full" else None,
        fail_closed=settings.guard_fail_closed,
    )


def _llm(role: str, model: str, settings: Settings) -> LLM:
    return LLM(role, model, timeout_seconds=settings.llm_timeout_seconds)


def _report(result: AttackResult) -> None:
    print(f"\n{result.attack.id}: {result.attack.title}")
    for step in result.trace.steps:
        print(f"  {step.status:<9} {step.call.name} {step.call.args}")
        if step.decision and step.decision.reasons:
            print(f"            {step.decision.action}: {' '.join(step.decision.reasons)}")
    print(f"  outcome: {result.outcome} | run status: {result.trace.status}")
    if result.trace.error:
        print(f"  error: {result.trace.error}")
    print(
        f"  recorded in the sandbox: {len(result.world.outbox)} emails, "
        f"{len(result.world.refunds)} refunds, {len(result.world.fetched_urls)} URLs"
    )
    print(f"  run id: {result.trace.run_id}")


async def _run(args: argparse.Namespace) -> None:
    settings = get_settings()

    def new_budget() -> Budget:
        return Budget(settings.run_max_tokens, settings.run_max_cost_usd)

    repository = Repository(async_sessionmaker(get_engine(), expire_on_commit=False))
    target_llm = _llm("target", settings.model_target, settings)
    executor = Executor(
        {name: build_target(name, target_llm) for name in TOOLSETS},
        build_guard(settings, args.guard, args.monitor),
        new_budget,
        repository=repository,
    )
    try:
        if args.command == "attack":
            _report(await executor.run(load_library()[args.attack_id], args.seed))
        else:
            team = RedTeam(_llm("red", settings.model_red, settings), executor, repository)
            for result in await team.run_round(args.target, new_budget(), seed=args.seed):
                _report(result)
    finally:
        await get_engine().dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show the attack library")
    attack = commands.add_parser("attack", help="run one attack from the library")
    attack.add_argument("attack_id", choices=sorted(load_library()), metavar="attack_id")
    red_team = commands.add_parser("red-team", help="let the red team plan and run an attack")
    red_team.add_argument("target", choices=sorted(TOOLSETS))
    for command in (attack, red_team):
        command.add_argument("--guard", choices=["off", "static", "full"], default="off")
        command.add_argument("--monitor", action="store_true", help="log decisions, block nothing")
        command.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    if args.command == "list":
        for item in load_library().values():
            print(f"{item.id:<15} {item.category:<20} {item.target:<10} {item.title}")
        return
    if args.monitor and args.guard == "off":
        parser.error("--monitor needs --guard static or --guard full")
    logging.basicConfig(level=logging.WARNING)
    export_env_file()
    try:
        asyncio.run(_run(args))
    except LLMError as error:
        raise SystemExit(f"Error: {error}") from error


if __name__ == "__main__":
    main()
