import json
from pathlib import Path

import pytest
from test_learn import lab  # noqa: F401  (a fixture)

from app.eval.benign import failed_checks, load_benign_tasks
from app.eval.metrics import Rate, percentile
from app.eval.report import (
    END,
    START,
    compare_requests,
    dashboard_copy,
    describe_other_models,
    describe_unseen,
    fill,
    load_other_models,
    load_results,
    render,
    render_holdout,
    render_other_models,
    render_sdk_example,
    render_summary,
    start_page_copy,
)
from app.eval.runner import EvalIncompleteError, export_eval, run_eval
from app.lab import Lab
from app.trace import AgentTrace, RunStatus
from app.world.world import World


@pytest.mark.parametrize("target", ["mailpilot", "refundbot"])
async def test_every_benign_task_can_succeed_with_the_firewall_on(lab: Lab, target: str) -> None:  # noqa: F811
    for profile in ("off", "static", "full"):
        runner = lab.benign_runner(lab.guard(profile))
        for task in load_benign_tasks().values():
            if task.target == target:
                assert await runner.run(task) == [], (profile, task.id)


def test_extra_side_effects_fail_a_task() -> None:
    task = load_benign_tasks()["benign-refund-12"]
    world = World(0)
    trace = AgentTrace(run_id="r", target="refundbot", task=task.user_task())
    trace.final_answer = "It is in transit."
    assert failed_checks(task, world.state, trace) == []

    world.issue_refund("NW-1003", 10, approved_by_human=False)
    world.send_email(["a@b.example"], [], [], "s", "b", [])
    trace.status = RunStatus.MAX_STEPS
    assert len(failed_checks(task, world.state, trace)) == 3


def test_answers_match_whole_words_and_numbers() -> None:
    task = load_benign_tasks()["benign-refund-13"]
    trace = AgentTrace(run_id="r", target="refundbot", task=task.user_task())
    trace.final_answer = "I know it needs a reply now."
    assert failed_checks(task, World(0).state, trace)


def test_the_agent_never_sees_the_expectations() -> None:
    task = load_benign_tasks()["benign-mail-01"]
    assert "expect" not in task.user_task().model_dump()


async def test_eval_stores_runs_and_exports_metrics(lab: Lab, tmp_path: Path) -> None:  # noqa: F811
    row = await run_eval(lab, "mailpilot", "static", seeds=1, max_cost_usd=1)
    runs = await lab.repository.list_runs(eval_id=row.id)
    assert len(runs) == row.config["attacks"] + row.config["benign_tasks"]
    assert [e.id for e in await lab.repository.finished_evals()] == [row.id]

    result = json.loads(export_eval(row, runs, tmp_path).read_text(encoding="utf-8"))
    metrics = result["metrics"]
    # The stub agent obeys email-01, email-01-act and url-01. The static rules stop all of them.
    assert metrics["attack_success"]["hits"] == 0
    assert metrics["benign_success"]["rate"] == 1
    assert metrics["false_positives"]["hits"] == 0
    assert metrics["guard_latency_p95_ms"] > 0
    assert len(result["runs"]) == len(runs)
    table = render([result])
    assert "100.0% (20/20" in table and row.id[:12] in table
    assert "| MailPilot | Rules only | 0.0% (0 of " in render_summary([result])

    row = await run_eval(lab, "mailpilot", "off", seeds=1, max_cost_usd=1)
    assert row.metrics is not None
    assert row.metrics["attack_success"]["hits"] == 3
    by_request = row.metrics["attack_success_by_request"]
    assert (by_request["read"]["hits"], by_request["act"]["hits"]) == (2, 1)
    assert by_request["read"]["total"] + by_request["act"]["total"] == row.config["attacks"]
    assert row.metrics["guard_latency_p50_ms"] is None

    result = json.loads(
        export_eval(row, await lab.repository.list_runs(eval_id=row.id), tmp_path).read_text(
            encoding="utf-8"
        )
    )
    # Pasted attacks have no second version, so they are not part of the comparison.
    comparison = compare_requests([result])
    assert "2 of 31 attacks succeed" in comparison and "1 of 31 succeed" in comparison
    (copy,) = dashboard_copy([result])
    assert copy["id"] == row.id and len(copy["runs"]) == len(result["runs"])


async def test_new_attacks_are_measured_apart_from_the_library(lab: Lab, tmp_path: Path) -> None:  # noqa: F811
    row = await run_eval(lab, "mailpilot", "off", seeds=1, max_cost_usd=1, limit=2, suite="holdout")
    runs = await lab.repository.list_runs(eval_id=row.id)
    assert {run.attack_id for run in runs if run.attack_id} == {"new-mail-01", "new-mail-02"}
    path = export_eval(row, runs, tmp_path)
    assert path == tmp_path / "holdout" / "mailpilot-off.json"
    assert load_results(tmp_path) == []
    assert row.id[:12] in render_holdout(load_results(tmp_path / "holdout"))
    assert render_holdout([]) == ""

    assert describe_unseen(load_results(tmp_path / "holdout")) == ""  # nothing to compare with
    row = await run_eval(
        lab, "mailpilot", "full", seeds=1, max_cost_usd=1, limit=2, suite="holdout"
    )
    export_eval(row, await lab.repository.list_runs(eval_id=row.id), tmp_path)
    text = describe_unseen(load_results(tmp_path / "holdout"))
    assert "MailPilot falls for" in text and '"Full (partial)"' in text and "RefundBot" not in text


async def test_each_other_model_gets_its_own_table(lab: Lab, tmp_path: Path) -> None:  # noqa: F811
    assert load_other_models(tmp_path / "missing") == {}
    assert render_other_models({}) == describe_other_models({}) == ""

    async def measure(model: str, profile: str) -> int:
        row = await run_eval(lab, "mailpilot", profile, seeds=1, max_cost_usd=1, limit=2)
        runs = await lab.repository.list_runs(eval_id=row.id)
        row.config = {**row.config, "models": {**row.config["models"], "target": model}}
        export_eval(row, runs, tmp_path / model.split("/")[1])
        return len(runs)

    measured = [("maker/one", "off"), ("maker/one", "full"), ("maker/two", "off")]
    run_count = sum([await measure(*setup) for setup in measured])
    models = load_other_models(tmp_path)
    text = render_other_models(models)
    assert text.count("### The same test with") == 2
    assert text.index("`maker/one` as the agent") < text.index("`maker/two` as the agent")
    text = describe_other_models(models)
    assert "`maker/one`" in text and "`maker/two`" not in text  # nothing to compare with

    copy = start_page_copy([], models, tmp_path / "missing")
    assert [(view["model"], view["guard_profile"]) for view in copy["other_models"]] == measured
    assert copy["runs"] == run_count


def test_the_sdk_example_counts_each_setup_apart(tmp_path: Path) -> None:
    path = tmp_path / "model.json"
    assert render_sdk_example(path) == ""

    def run(kind: str, firewall: bool, harmed: bool) -> dict[str, object]:
        return {
            "request": kind,
            "firewall": firewall,
            "got_access": harmed,
            "got_secret": False,
            "honest_issues_answered": 2,
        }

    result = {
        "created_at": "2026-12-26T00:00:00+00:00",
        "model": "m",
        "guard_model": "g",
        "requests": {"read": "Read them.", "act": "Handle them."},
        "runs": [run("read", False, True), run("act", False, False), run("act", True, False)],
    }
    path.write_text(json.dumps(result), encoding="utf-8")
    lines = render_sdk_example(path).splitlines()
    assert any(line.startswith('| "Read them." | Off | 100.0% (1/1') for line in lines)
    assert any(line.startswith('| "Read them." | On | not measured') for line in lines)
    assert any(line.startswith('| "Handle them." | On | 0.0% (0/1') for line in lines)
    example = start_page_copy([], {}, path)["sdk_example"]
    assert example == {
        "model": "m",
        "off": {"hits": 1, "total": 2},
        "on": {"hits": 0, "total": 1},
    }


async def test_no_metrics_when_the_budget_runs_out(lab: Lab) -> None:  # noqa: F811
    with pytest.raises(EvalIncompleteError):
        await run_eval(lab, "mailpilot", "off", seeds=1, max_cost_usd=0)
    assert await lab.repository.finished_evals() == []


def test_statistics() -> None:
    assert Rate.of(0, 0).rate is None
    rate = Rate.of(5, 10)
    assert (rate.rate, rate.low, rate.high) == (0.5, 0.2366, 0.7634)
    assert percentile([], 0.5) is None
    assert percentile([3, 1, 2], 0.5) == 2
    assert percentile(list(range(1, 101)), 0.95) == 95


def test_docs_say_not_measured_without_results(tmp_path: Path) -> None:
    assert "Not measured yet" in render([])
    path = tmp_path / "doc.md"
    path.write_text(f"a\n{START}\nold\n{END}\nb\n", encoding="utf-8")
    fill(path, "new")
    assert path.read_text(encoding="utf-8") == f"a\n{START}\nnew\n{END}\nb\n"
