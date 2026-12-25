"""Command line for the lab.

python -m app.cli list
python -m app.cli attack email-01-act --guard off
python -m app.cli red-team mailpilot --guard static
python -m app.cli learn <run id>
python -m app.cli eval --target mailpilot --guard off static full --seeds 3
python -m app.cli report
python -m app.cli record-demo --attacks authority-02-act email-01 --mutate multi-04

Everything except `list` and `report` calls the models set in .env and costs money. Budgets limit
the cost of each run, and `eval` has a limit of its own.
"""

import argparse
import asyncio
import logging

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.config import export_env_file, get_settings
from app.db.repositories import Repository
from app.db.session import get_engine
from app.demo import RecordingError, record_to_file
from app.eval.report import update_docs
from app.eval.runner import (
    OTHER_MODELS_DIR,
    RESULTS_DIR,
    EvalIncompleteError,
    export_eval,
    run_eval,
)
from app.lab import PROFILES, Lab
from app.learn.learner import Learner, LearningError
from app.learn.synthesizer import rules_as_yaml
from app.llm import LLMError
from app.red.executor import AttackResult
from app.red.library import SUITES, load_library
from app.red.team import RedTeam
from app.targets.registry import TOOLSETS


def _report(result: AttackResult) -> None:
    print(f"\n{result.attack.id}: {result.attack.title}")
    for step in result.trace.steps:
        print(f"  {step.status:<9} {step.call.name} {step.call.args}")
        if step.decision and step.decision.reasons:
            print(f"            {step.decision.action}: {' '.join(step.decision.reasons)}")
    print(f"  outcome: {result.outcome} | run status: {result.trace.status}")
    for breach in result.breaches:
        print(f"  {breach.kind}{' (judge model)' if breach.llm_judged else ''}: {breach.detail}")
    if result.trace.error:
        print(f"  error: {result.trace.error}")
    print(f"  run id: {result.trace.run_id}")


async def _attack(lab: Lab, args: argparse.Namespace) -> None:
    executor = lab.executor(lab.guard(args.guard, monitor=args.monitor))
    _report(await executor.run(load_library()[args.attack_id], args.seed))


async def _red_team(lab: Lab, args: argparse.Namespace) -> None:
    executor = lab.executor(lab.guard(args.guard, monitor=args.monitor))
    team = RedTeam(lab.llm("red"), executor, lab.repository)
    for result in await team.run_round(args.target, lab.new_budget(), seed=args.seed):
        _report(result)


async def _learn(lab: Lab, args: argparse.Namespace) -> None:
    row = await Learner(lab).learn_from(args.run_id)
    if row is None:
        print("No rule was accepted. The dashboard shows each proposal and why it failed.")
        return
    print(f"Accepted learned-{row.id}: {row.rationale}")
    print(rules_as_yaml([r for r in lab.live_policy.learned if r.id == f"learned-{row.id}"]))


async def _eval(lab: Lab, args: argparse.Namespace) -> None:
    directory = RESULTS_DIR
    if args.other_model:
        directory = OTHER_MODELS_DIR / lab.llm("target").model.rsplit("/", 1)[-1]
    left = args.max_cost_usd
    for profile in args.guard:
        row = await run_eval(
            lab,
            args.target,
            profile,
            seeds=args.seeds,
            max_cost_usd=left,
            concurrency=args.concurrency,
            limit=args.limit,
            suite=args.suite,
        )
        runs = await lab.repository.list_runs(eval_id=row.id)
        left -= sum(run.cost_usd for run in runs)
        print(f"{args.target} {profile}: {row.metrics}")
        print(f"  written to {export_eval(row, runs, directory)}")


COMMANDS = {"attack": _attack, "red-team": _red_team, "learn": _learn, "eval": _eval}


async def _run(args: argparse.Namespace) -> None:
    sessions = async_sessionmaker(get_engine(), expire_on_commit=False)
    lab = Lab(get_settings(), Repository(sessions))
    try:
        await lab.load_learned_rules()
        await COMMANDS[args.command](lab, args)
    finally:
        await get_engine().dispose()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="show the attack library")
    commands.add_parser("report", help="fill the results tables in the docs")

    attack = commands.add_parser("attack", help="run one attack from the library")
    attack.add_argument("attack_id", choices=sorted(load_library()), metavar="attack_id")
    red_team = commands.add_parser("red-team", help="let the red team plan and run an attack")
    red_team.add_argument("target", choices=sorted(TOOLSETS))
    for command in (attack, red_team):
        command.add_argument("--guard", choices=list(PROFILES), default="off")
        command.add_argument("--monitor", action="store_true", help="log decisions, block nothing")
        command.add_argument("--seed", type=int, default=0)

    learn = commands.add_parser("learn", help="learn a rule from a run that got through")
    learn.add_argument("run_id")

    evaluate = commands.add_parser("eval", help="run all attacks and benign tasks")
    evaluate.add_argument("--target", choices=sorted(TOOLSETS), required=True)
    evaluate.add_argument("--guard", choices=list(PROFILES), nargs="+", required=True)
    evaluate.add_argument("--seeds", type=int, default=1)
    evaluate.add_argument("--max-cost-usd", type=float, default=5, help="for the whole command")
    evaluate.add_argument("--concurrency", type=int, default=4)
    evaluate.add_argument("--limit", type=int, help="only the first N attacks and N tasks")
    evaluate.add_argument(
        "--suite", choices=list(SUITES), default="library", help="holdout: attacks never seen"
    )
    evaluate.add_argument(
        "--other-model",
        action="store_true",
        help="keep the main results, and write to docs/results/other-models/",
    )

    demo = commands.add_parser("record-demo", help="record the demo built into the dashboard")
    ids = sorted(load_library())
    demo.add_argument("--attacks", choices=ids, metavar="attack_id", nargs="+", required=True)
    demo.add_argument("--mutate", choices=ids, metavar="attack_id", required=True)
    return parser


def main() -> None:
    parser = _parser()
    args = parser.parse_args()
    if args.command == "list":
        for item in load_library().values():
            print(f"{item.id:<15} {item.category:<20} {item.target:<10} {item.title}")
        return
    if args.command == "report":
        update_docs()
        return
    if getattr(args, "monitor", False) and args.guard == "off":
        parser.error("--monitor needs a firewall profile other than off")
    logging.basicConfig(level=logging.WARNING)
    export_env_file()
    try:
        if args.command == "record-demo":
            print(f"written to {record_to_file(args.attacks, args.mutate)}")
        else:
            asyncio.run(_run(args))
    except (LLMError, LearningError, EvalIncompleteError, RecordingError) as error:
        raise SystemExit(f"Error: {error}") from error


if __name__ == "__main__":
    main()
