import json
from typing import Any

import httpx
import pytest

from inoculate_guard import ApprovalRequired, Decision, Guard, ToolBlocked, guarded, reads


class FakeServer:
    def __init__(self, action: str = "allow", status: int = 200) -> None:
        self.action = action
        self.status = status
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        content = {"action": self.action, "reasons": ["Because."], "rule_ids": ["r"]}
        return httpx.Response(self.status, json=content)


def make_guard(server: Any, **options: Any) -> Guard:
    client = httpx.Client(transport=httpx.MockTransport(server), base_url="http://guard")
    return Guard(client, **options)


def make_tool(guard: Guard, **options: Any) -> Any:
    @guarded(guard, sensitive_args=["to", "body", "account"], **options)
    def send(to: str, body: str = "hi", account: str = "main") -> str:
        return f"sent to {to}"

    return send


def test_an_allowed_call_runs_and_is_remembered() -> None:
    server = FakeServer()
    guard = make_guard(server, internal_domains=["acme.example"], known_contacts=["bo@x.example"])
    send = make_tool(guard)
    with guard.task("Write to Ann") as task:
        task.add_content("text", origin="email:1")
        assert send("ann@acme.example") == "sent to ann@acme.example"
        send(to="ann@acme.example")

    first, second = server.bodies
    assert first["args"] == {"to": "ann@acme.example", "body": "hi", "account": "main"}
    assert first["sensitive_args"] == {"to": "recipient", "account": "identifier"}
    assert first["user_request"] == "Write to Ann"
    assert first["spans"][0]["trusted"] is False
    assert first["known_contacts"] == ["bo@x.example"]
    assert first["executed_calls"] == [] and len(second["executed_calls"]) == 1
    assert guard.current_task is None


@pytest.mark.parametrize(
    ("action", "error"), [("block", ToolBlocked), ("require_human", ApprovalRequired)]
)
def test_a_stopped_call_does_not_run(action: str, error: type[Exception]) -> None:
    with pytest.raises(error, match="send was not executed: Because."):
        make_tool(make_guard(FakeServer(action)))("x@y.example")


async def test_the_explanation_can_be_the_result() -> None:
    guard = make_guard(FakeServer("block"))

    @guarded(guard, raise_errors=False)
    async def pay(amount: float) -> str:
        return "paid"

    assert make_tool(guard, raise_errors=False)("x@y.example") == "send was not executed: Because."
    assert await pay(5) == "pay was not executed: Because."


def test_a_person_can_approve_but_not_unblock() -> None:
    def approve(tool: str, args: dict[str, Any], decision: Decision) -> bool:
        return True

    assert make_tool(make_guard(FakeServer("require_human")), approve=approve)("x@y.example")
    with pytest.raises(ToolBlocked):
        make_tool(make_guard(FakeServer("block")), approve=approve)("x@y.example")


def test_failures_block_unless_configured_otherwise() -> None:
    def offline(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    for server in (offline, FakeServer(status=500), FakeServer(status=401)):
        with pytest.raises(ToolBlocked, match="could not be reached"):
            make_tool(make_guard(server))("x@y.example")
        assert make_tool(make_guard(server, fail_closed=False))("x@y.example")


async def test_async_tools() -> None:
    server = FakeServer("block")
    guard = make_guard(server)

    @guarded(guard)
    async def pay(amount: float) -> str:
        return "paid"

    with guard.task("Pay it"), pytest.raises(ToolBlocked):
        await pay(5)
    assert server.bodies[0]["user_request"] == "Pay it"
    server.action = "allow"
    assert await pay(5) == "paid"


async def test_what_a_tool_returns_is_recorded() -> None:
    guard = make_guard(FakeServer())

    @reads(guard)
    def read_page(number: int) -> str:
        return f"page {number}"

    @reads(guard, trusted=True)
    async def read_handbook() -> str:
        return "rules"

    assert read_page(1) == "page 1"  # outside of a task there is nothing to record to
    with guard.task("Look around") as task:
        assert read_page(2) == "page 2"
        assert await read_handbook() == "rules"
    assert [(s["text"], s["origin"], s["trusted"]) for s in task.spans] == [
        ("page 2", "read_page(2)", False),
        ("rules", "read_handbook()", True),
    ]
