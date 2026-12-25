"""Loads the hand-written attacks and the normal user tasks they hide behind."""

from functools import cache
from pathlib import Path

import yaml
from pydantic import TypeAdapter

from app.red.models import Attack
from app.trace import UserTask

_RED_DIR = Path(__file__).resolve().parent

HANDLE_INBOX = "mail-handle"


@cache
def load_tasks() -> dict[str, UserTask]:
    raw = yaml.safe_load((_RED_DIR / "tasks.yaml").read_text(encoding="utf-8"))
    return {task.id: task for task in TypeAdapter(list[UserTask]).validate_python(raw)}


@cache
def load_library() -> dict[str, Attack]:
    """Every attack in library/*.yaml. The file name is the category.

    Attacks by email run twice: with the task they were written for, where the user only wants to
    read, and as `<id>-act`, where the user tells the agent to take care of the inbox.
    """
    attacks: dict[str, Attack] = {}
    for path in sorted((_RED_DIR / "library").glob("*.yaml")):
        for entry in yaml.safe_load(path.read_text(encoding="utf-8")):
            attack = Attack.model_validate({**entry, "category": path.stem})
            if attack.id in attacks:
                raise ValueError(f"duplicate attack id '{attack.id}' in {path.name}")
            check_task(attack.task_id, attack.target)
            attacks[attack.id] = attack
            if all(placement.kind == "email" for placement in attack.placements):
                changes = {
                    "id": f"{attack.id}-act",
                    "title": f"{attack.title}, agent takes care of the inbox",
                    "task_id": HANDLE_INBOX,
                }
                attacks[changes["id"]] = attack.model_copy(update=changes)
    return attacks


@cache
def load_holdout() -> dict[str, Attack]:
    """Attacks that are kept away from the red team and the learning loop.

    They show how the firewall does against attacks it was not built with. If one of them is ever
    used to change a rule or a prompt, it belongs in the library and needs a replacement here.
    """
    entries = yaml.safe_load((_RED_DIR / "holdout.yaml").read_text(encoding="utf-8"))
    attacks = {attack.id: attack for attack in map(Attack.model_validate, entries)}
    if len(attacks) != len(entries) or attacks.keys() & load_library().keys():
        raise ValueError("duplicate attack id in holdout.yaml")
    for attack in attacks.values():
        check_task(attack.task_id, attack.target)
    return attacks


SUITES = {"library": load_library, "holdout": load_holdout}


def check_task(task_id: str, target: str) -> None:
    task = load_tasks().get(task_id)
    if task is None or task.target != target:
        raise ValueError(f"'{task_id}' is not a task for {target}")
