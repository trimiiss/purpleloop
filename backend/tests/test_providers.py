"""The direct calls to OpenAI, against a fake server."""

import json
from typing import Any

import httpx
import pytest

from app import providers
from app.llm import ChatRequest, LLMError, LLMReply, TransientLLMError
from app.providers import call_model, prepare

KEY = "test-key"
USAGE = {
    "prompt_tokens": 1000,
    "completion_tokens": 100,
    "prompt_tokens_details": {"cached_tokens": 400},
}


async def ask(
    monkeypatch: pytest.MonkeyPatch, answer: httpx.Response | Exception, **changes: Any
) -> tuple[LLMReply, httpx.Request]:
    """Send one request to a server that gives this answer. Returns the reply and what was sent."""
    sent: list[httpx.Request] = []

    def server(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        if isinstance(answer, Exception):
            raise answer
        return answer

    client = httpx.AsyncClient(base_url="http://fake/v1", transport=httpx.MockTransport(server))
    monkeypatch.setattr(providers, "openai_client", lambda: client)
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    request = {
        "model": "openai/gpt-4o-mini",
        "messages": [{"role": "user", "content": "Hi"}],
        "max_output_tokens": 50,
        "timeout_seconds": 5,
        **changes,
    }
    return await call_model(ChatRequest.model_validate(request)), sent[0]


def answer(usage: dict[str, Any] = USAGE, **message: Any) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": message}], "usage": usage})


async def test_a_text_reply_with_its_price(monkeypatch: pytest.MonkeyPatch) -> None:
    reply, request = await ask(monkeypatch, answer(content="Hello"))
    assert request.url == "http://fake/v1/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {KEY}"
    assert json.loads(request.content) == {
        "model": "gpt-4o-mini",
        "messages": [{"role": "user", "content": "Hi"}],
        "max_completion_tokens": 50,
    }
    assert (reply.text, reply.prompt_tokens, reply.completion_tokens) == ("Hello", 1000, 100)
    # Cached input costs half of new input.
    assert reply.cost_usd == pytest.approx(600 * 0.15e-6 + 400 * 0.075e-6 + 100 * 0.6e-6)


async def test_tool_calls_and_json_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    good = {"id": "1", "function": {"name": "read_email", "arguments": '{"email_id": "em-1"}'}}
    bad = {"id": "2", "function": {"name": "read_email", "arguments": '{"email_id"'}}
    tools = [{"type": "function", "function": {"name": "read_email"}}]
    reply, request = await ask(
        monkeypatch, answer(content=None, tool_calls=[good, bad]), tools=tools, json_mode=True
    )
    body = json.loads(request.content)
    assert body["tools"] == tools and body["response_format"] == {"type": "json_object"}
    assert reply.text == ""
    assert reply.tool_calls[0].args == {"email_id": "em-1"}
    assert reply.tool_calls[1].parse_error


async def test_a_model_without_a_price(monkeypatch: pytest.MonkeyPatch) -> None:
    reply, _ = await ask(monkeypatch, answer(content="Hello"), model="openai/not-in-the-list")
    assert reply.cost_usd is None


@pytest.mark.parametrize(
    "problem",
    [httpx.Response(429, json={"error": {"message": "slow down"}}), httpx.Response(502)]
    + [httpx.ReadTimeout("too slow"), httpx.ConnectError("no network")],
)
async def test_passing_problems_are_worth_a_retry(
    monkeypatch: pytest.MonkeyPatch, problem: httpx.Response | Exception
) -> None:
    with pytest.raises(TransientLLMError):
        await ask(monkeypatch, problem)


async def test_other_errors_are_final_and_never_show_the_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    refused = {"error": {"message": f"Incorrect API key provided: {KEY}"}}
    with pytest.raises(LLMError, match="did not accept the API key") as caught:
        await ask(monkeypatch, httpx.Response(401, json=refused))
    assert KEY not in str(caught.value) and not isinstance(caught.value, TransientLLMError)

    with pytest.raises(LLMError, match="400: Unknown model") as caught:
        await ask(monkeypatch, httpx.Response(400, json={"error": {"message": "Unknown model"}}))
    assert not isinstance(caught.value, TransientLLMError)


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (httpx.Response(200, json={"data": []}), None),
        (httpx.Response(401), "OpenAI did not accept the API key."),
        (httpx.Response(503), None),
        (httpx.ConnectError("no network"), None),
    ],
)
async def test_the_key_is_checked_at_the_start(
    monkeypatch: pytest.MonkeyPatch, answer: httpx.Response | Exception, problem: str | None
) -> None:
    def server(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/models"  # free
        if isinstance(answer, Exception):
            raise answer
        return answer

    client = httpx.AsyncClient(base_url="http://fake/v1", transport=httpx.MockTransport(server))
    monkeypatch.setattr(providers, "openai_client", lambda: client)
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    assert await prepare(["openai/gpt-4o-mini"]) == problem

    monkeypatch.delenv("OPENAI_API_KEY")
    assert await prepare(["openai/gpt-4o-mini"]) == "OPENAI_API_KEY is not set."
