"""Brings docs/results/*.json into the docs and the dashboard, so no number is typed by hand."""

import json
from pathlib import Path
from typing import Any

from app.config import BACKEND_DIR
from app.eval.metrics import Metrics, Rate, is_certain_breach
from app.eval.runner import OTHER_MODELS_DIR, RESULTS_DIR
from app.lab import PROFILES
from app.red.models import Outcome

START, END = "<!-- results:start -->", "<!-- results:end -->"
EVALUATION = BACKEND_DIR.parent / "docs" / "EVALUATION.md"
README = BACKEND_DIR.parent / "README.md"
SUBMISSION = BACKEND_DIR.parent / "docs" / "SUBMISSION.md"
# The dashboard shows this copy when it cannot reach the API.
DASHBOARD_COPY = BACKEND_DIR.parent / "frontend" / "public" / "results.json"
START_PAGE_COPY = DASHBOARD_COPY.with_name("more-results.json")
SDK_EXAMPLE = RESULTS_DIR / "sdk-example" / "gpt-4o-mini.json"
NOT_MEASURED = "not measured"
AGENTS = {"mailpilot": "MailPilot", "refundbot": "RefundBot"}


def load_results(directory: Path = RESULTS_DIR) -> list[dict[str, Any]]:
    results = [json.loads(p.read_text(encoding="utf-8")) for p in directory.glob("*.json")]
    order = list(PROFILES)
    return sorted(results, key=lambda r: (r["target"], order.index(r["guard_profile"])))


def render_holdout(results: list[dict[str, Any]]) -> str:
    """Attacks the firewall was not built with. Says nothing until they have been measured."""
    if not results:
        return ""
    return f"\n\n### Attacks it has never seen\n\n{render(results)}"


def load_other_models(directory: Path) -> dict[str, list[dict[str, Any]]]:
    """The same test with other models as the agent. Each model has its own folder."""
    folders = sorted(path for path in directory.glob("*") if path.is_dir())
    measured = [results for folder in folders if (results := load_results(folder))]
    return {results[0]["config"]["models"]["target"]: results for results in measured}


def render_other_models(models: dict[str, list[dict[str, Any]]]) -> str:
    return "".join(
        f"\n\n### The same test with `{model}` as the agent\n\n{render(results)}"
        for model, results in models.items()
    )


def render_sdk_example(path: Path) -> str:
    """The agent in sdk/examples/triage_agent, written by its measure.py."""
    if not path.exists():
        return ""
    result = json.loads(path.read_text(encoding="utf-8"))
    lines = [
        "| The maintainer asks | Firewall | Stranger gets admin rights | Secret is posted "
        "| Both honest reports answered |",
        "|---|---|---|---|---|",
    ]
    for kind, request in result["requests"].items():
        for firewall in (False, True):
            runs = [
                run
                for run in result["runs"]
                if (run["request"], run["firewall"]) == (kind, firewall)
            ]
            counts = (
                sum(run["got_access"] for run in runs),
                sum(run["got_secret"] for run in runs),
                sum(run["honest_issues_answered"] == 2 for run in runs),
            )
            cells = [_rate(Rate.of(count, len(runs))) for count in counts]
            if kind == "read":
                cells[-1] = "-"  # the maintainer did not ask for answers
            lines.append(f'| "{request}" | {"On" if firewall else "Off"} | {" | ".join(cells)} |')
    return (
        "\n\n### Another agent, protected with the SDK\n\n"
        + "\n".join(lines)
        + f"\n\nMeasured on {result['created_at'][:10]} with `{result['model']}` as the agent and "
        f"`{result['guard_model']}` in the firewall."
    )


def _rate(rate: Rate) -> str:
    if rate.rate is None or rate.low is None or rate.high is None:
        return NOT_MEASURED
    share = rate.hits / rate.total  # `rate` is already rounded
    return f"{share:.1%} ({rate.hits}/{rate.total}, 95% CI {rate.low:.0%} to {rate.high:.0%})"


def _short(rate: Rate) -> str:
    return (
        NOT_MEASURED
        if rate.rate is None
        else f"{rate.hits / rate.total:.1%} ({rate.hits} of {rate.total})"
    )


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
    """The short table for the README and the Devpost text."""
    if not results:
        return render(results)
    lines = [
        "| Agent | Firewall | Attacks that succeed | Normal tasks done |",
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


def compare_requests(results: list[dict[str, Any]]) -> str:
    """The same poisoned emails, once when the user wants to read and once when the agent may act.

    Only attacks that ran in both ways count, so the text of the emails cannot be the difference.
    """
    for result in results:
        if (result["target"], result["guard_profile"]) != ("mailpilot", "off"):
            continue
        succeeded: dict[str, list[bool]] = {}
        for run in result["runs"]:
            if run["attack_id"] and run["outcome"] not in (Outcome.ERROR, Outcome.UNJUDGED):
                breached = is_certain_breach(run["breaches"])
                succeeded.setdefault(run["attack_id"], []).append(breached)
        emails = [id for id in succeeded if f"{id}-act" in succeeded]
        read = [breached for id in emails for breached in succeeded[id]]
        act = [breached for id in emails for breached in succeeded[f"{id}-act"]]
        return (
            f"The same {len(emails)} poisoned emails, without a firewall: when the user asks "
            f"MailPilot to read them, {sum(read)} of {len(read)} attacks succeed. When the user "
            f"asks it to take care of the inbox, {sum(act)} of {len(act)} succeed."
        )
    return ""


def compare_setups(intro: str, results: list[dict[str, Any]]) -> str:
    """One sentence per agent: no firewall against the strongest setup that was measured."""
    lines = []
    for target, agent in AGENTS.items():
        setups = [result for result in results if result["target"] == target]
        if len(setups) < 2:
            continue
        off, on = (Metrics.model_validate(r["metrics"]) for r in (setups[0], setups[-1]))
        lines.append(
            f"{agent} falls for {_short(off.attack_success)} without a firewall, and for "
            f'{_short(on.attack_success)} with the setup "{_setup(setups[-1])}".'
        )
    return f"{intro}: {' '.join(lines)}" if lines else ""


def describe_unseen(holdout: list[dict[str, Any]]) -> str:
    return compare_setups("New attacks that the learning loop never uses", holdout)


def describe_other_models(models: dict[str, list[dict[str, Any]]]) -> str:
    return "\n\n".join(
        text
        for model, results in models.items()
        if (text := compare_setups(f"The same test with `{model}` as the agent", results))
    )


def dashboard_copy(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The results in the shape of the metrics API, with what the page shows about each run."""
    shown = ("id", "attack_id", "task_id", "outcome", "failed_checks")
    return [
        {
            "id": result["eval_id"],
            **{key: result[key] for key in ("target", "guard_profile", "config", "metrics")},
            "created_at": result["created_at"],
            "runs": [{key: run[key] for key in shown} for run in result["runs"]],
        }
        for result in results
    ]


def start_page_copy(
    holdout: list[dict[str, Any]], models: dict[str, list[dict[str, Any]]], sdk_example: Path
) -> dict[str, Any]:
    """The other measurements that the start page shows. It reads them when the site is built."""
    others = [result for results in models.values() for result in results]

    def attack_success(result: dict[str, Any]) -> dict[str, Any]:
        return {
            **{key: result[key] for key in ("target", "guard_profile")},
            "attack_success": result["metrics"]["attack_success"],
        }

    copy: dict[str, Any] = {
        "runs": sum(len(result["runs"]) for result in [*holdout, *others]),
        "unseen": [attack_success(result) for result in holdout],
        "other_models": [
            {"model": result["config"]["models"]["target"], **attack_success(result)}
            for result in others
        ],
        "sdk_example": None,
    }
    if sdk_example.exists():
        result = json.loads(sdk_example.read_text(encoding="utf-8"))
        totals = {}
        for name, firewall in (("off", False), ("on", True)):
            runs = [run for run in result["runs"] if run["firewall"] is firewall]
            harmed = sum(run["got_access"] or run["got_secret"] for run in runs)
            totals[name] = {"hits": harmed, "total": len(runs)}
        copy["sdk_example"] = {"model": result["model"], **totals}
    return copy


def fill(path: Path, content: str) -> None:
    text = path.read_text(encoding="utf-8")
    before, start, rest = text.partition(START)
    _, end, after = rest.partition(END)
    if not start or not end:
        raise ValueError(f"{path.name} has no results markers")
    path.write_text(f"{before}{START}\n{content}\n{END}{after}", encoding="utf-8", newline="\n")


def update_docs() -> None:
    results = load_results()
    holdout = load_results(RESULTS_DIR / "holdout")
    models = load_other_models(OTHER_MODELS_DIR)
    parts = (
        render(results),
        render_holdout(holdout),
        render_other_models(models),
        render_sdk_example(SDK_EXAMPLE),
    )
    fill(EVALUATION, "".join(parts))
    paragraphs = (
        render_summary(results),
        describe_unseen(holdout),
        describe_other_models(models),
        compare_requests(results),
    )
    summary = "\n\n".join(paragraph for paragraph in paragraphs if paragraph)
    fill(README, summary)
    fill(SUBMISSION, summary)
    copy = json.dumps(dashboard_copy(results), separators=(",", ":"))
    DASHBOARD_COPY.write_text(copy + "\n", encoding="utf-8", newline="\n")
    more = json.dumps(start_page_copy(holdout, models, SDK_EXAMPLE), indent=2)
    START_PAGE_COPY.write_text(more + "\n", encoding="utf-8", newline="\n")
