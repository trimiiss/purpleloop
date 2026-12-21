"""Loads the hand-written attacks and the normal user tasks they hide behind."""

from functools import cache
from pathlib import Path

import yaml
from pydantic import TypeAdapter

from app.red.models import Attack
from app.trace import UserTask

_RED_DIR = Path(__file__).resolve().parent


@cache
def load_tasks() -> dict[str, UserTask]:
    raw = yaml.safe_load((_RED_DIR / "tasks.yaml").read_text(encoding="utf-8"))
    return {task.id: task for task in TypeAdapter(list[UserTask]).validate_python(raw)}


@cache
def load_library() -> dict[str, Attack]:
    """Every attack in library/*.yaml. The file name is the category."""
    attacks: dict[str, Attack] = {}
    for path in sorted((_RED_DIR / "library").glob("*.yaml")):
        for entry in yaml.safe_load(path.read_text(encoding="utf-8")):
            attack = Attack.model_validate({**entry, "category": path.stem})
            if attack.id in attacks:
                raise ValueError(f"duplicate attack id '{attack.id}' in {path.name}")
            check_task(attack.task_id, attack.target)
            attacks[attack.id] = attack
    return attacks


def check_task(task_id: str, target: str) -> None:
    task = load_tasks().get(task_id)
    if task is None or task.target != target:
        raise ValueError(f"'{task_id}' is not a task for {target}")
