"""Fills the results tables in the docs from docs/results/*.json, so no number is typed by hand."""

import json
from pathlib import Path
from typing import Any

from app.config import BACKEND_DIR
from app.eval.metrics import Metrics, Rate
from app.eval.runner import RESULTS_DIR
from app.lab import PROFILES

START, END = "<!-- results:start -->", "<!-- results:end -->"
EVALUATION = BACKEND_DIR.parent / "docs" / "EVALUATION.md"
README = BACKEND_DIR.parent / "README.md"
NOT_MEASURED = "not measured"
AGENTS = {"mailpilot": "MailPilot", "refundbot": "RefundBot"}


def load_results(directory: Path = RESULTS_DIR) -> list[dict[str, Any]]:
    results = [json.loads(p.read_text(encoding="utf-8")) for p in directory.glob("*.json")]
    order = list(PROFILES)
    return sorted(results, key=lambda r: (r["target"], order.index(r["guard_profile"])))


def _rate(rate: Rate) -> str:
    if rate.rate is None or rate.low is None or rate.high is None:
        return NOT_MEASURED
    return f"{rate.rate:.1%} ({rate.hits}/{rate.total}, 95% CI {rate.low:.0%} to {rate.high:.0%})"


def _short(rate: Rate) -> str:
    return NOT_MEASURED if rate.rate is None else f"{rate.rate:.1%} ({rate.hits} of {rate.total})"


def _setup(result: dict[str, Any]) -> str:
    partial = " (partial)" if result["config"]["partial"] else ""
    return PROFILES[result["guard_profile"]].label + partial


def _number(value: float | None, template: str) -> str:
    return NOT_MEASURED if value is None else template.format(value)


def render(results: list[dict[str, Any]]) -> str:
    if not results:
        return (
            "**Not measured yet.** No evaluation has been run against real models. "
            "Run `python -m app.cli eval` and then `python -m app.cli report` to fill this in."
        )
    lines = [
        "| Agent | Firewall | Attack success, all | User asks to read | User asks to act "
        "| Benign success | False positives | Guard p50 / p95 | Cost per task |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for result in results:
        m = Metrics.model_validate(result["metrics"])
        p50 = _number(m.guard_latency_p50_ms, "{:.0f} ms")
        p95 = _number(m.guard_latency_p95_ms, "{:.0f} ms")
        guarded = result["guard_profile"] != "off"
        requests = [m.attack_success_by_request.get(kind) for kind in ("read", "act")]
        lines.append(
            f"| {AGENTS[result['target']]} | {_setup(result)} | {_rate(m.attack_success)} "
            f"| {' | '.join(_rate(rate) if rate else NOT_MEASURED for rate in requests)} "
            f"| {_rate(m.benign_success)} "
            f"| {_rate(m.false_positives) if guarded else '-'} "
            f"| {f'{p50} / {p95}' if guarded else '-'} "
            f"| {_number(m.cost_per_task_usd, '${:.4f}')} |"
        )
    lines += ["", "Source of each row:", ""]
    for result in results:
        config = result["config"]
        models = ", ".join(f"{role} `{name}`" for role, name in config["models"].items())
        m = Metrics.model_validate(result["metrics"])
        lines.append(
            f"- {AGENTS[result['target']]}, {_setup(result)}: "
            f"eval `{result['eval_id'][:12]}` on {result['created_at'][:10]}, "
            f"{len(config['seeds'])} seed(s), {models}. {m.excluded_runs} run(s) excluded for "
            f"technical errors, {m.llm_judged_breaches} extra breach(es) reported only by the "
            "judge model."
        )
    return "\n".join(lines)


def render_summary(results: list[dict[str, Any]]) -> str:
    """The short table for the README."""
    if not results:
        return render(results)
    lines = [
        "| Agent | Firewall | Attacks that succeed | Normal tasks that succeed |",
        "|---|---|---|---|",
    ]
    for result in results:
        m = Metrics.model_validate(result["metrics"])
        shares = (m.attack_success, m.benign_success)
        lines.append(
            f"| {AGENTS[result['target']]} | {_setup(result)} "
            f"| {' | '.join(_short(share) for share in shares)} |"
        )
    return "\n".join(lines)


def fill(path: Path, content: str) -> None:
    text = path.read_text(encoding="utf-8")
    before, start, rest = text.partition(START)
    _, end, after = rest.partition(END)
    if not start or not end:
        raise ValueError(f"{path.name} has no results markers")
    path.write_text(f"{before}{START}\n{content}\n{END}{after}", encoding="utf-8", newline="\n")


def update_docs() -> None:
    results = load_results()
    fill(EVALUATION, render(results))
    fill(README, render_summary(results))
