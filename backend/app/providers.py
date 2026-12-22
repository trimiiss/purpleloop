"""The network calls behind `app/llm.py`.

OpenAI models are called directly. Every other provider goes through LiteLLM, which takes seconds to
import and about a minute on a small server.
"""

import json
import os
from collections.abc import Iterable
from functools import cache
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import httpx

from app.llm import ChatRequest, LLMError, LLMReply, TransientLLMError
from app.trace import ToolCall

OPENAI = "openai/"
_WORTH_A_RETRY = {408, 409, 429}  # and every 5xx


async def prepare(models: Iterable[str]) -> str | None:
    """Get ready for the first run. Returns the problem when no run can work."""
    models = list(models)
    if any(not model.startswith(OPENAI) for model in models):
        _litellm()
    if any(model.startswith(OPENAI) for model in models):
        return await _openai_key_problem()
    return None


async def call_model(request: ChatRequest) -> LLMReply:
    if request.model.startswith(OPENAI):
        return await _call_openai(request)
    return await _call_litellm(request)


# OpenAI


@cache
def openai_client() -> httpx.AsyncClient:
    """One client for all calls, because setting up TLS each time is slow."""
    base_url = os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
    return httpx.AsyncClient(base_url=base_url)


def _openai_headers() -> dict[str, str]:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise LLMError("OPENAI_API_KEY is not set.")
    return {"Authorization": f"Bearer {key}"}


async def _openai_key_problem() -> str | None:
    """Listing the models is free and needs a valid key."""
    try:
        response = await openai_client().get("models", headers=_openai_headers(), timeout=5)
    except LLMError as error:
        return str(error)
    except httpx.TransportError:
        return None  # this says nothing about the key
    return str(_openai_error(response)) if response.status_code == 401 else None


async def _call_openai(request: ChatRequest) -> LLMReply:
    headers = _openai_headers()
    name = request.model.removeprefix(OPENAI)
    body: dict[str, Any] = {
        "model": name,
        "messages": request.messages,
        "max_completion_tokens": request.max_output_tokens,
    }
    if request.tools:
        body["tools"] = request.tools
    if request.json_mode:
        body["response_format"] = {"type": "json_object"}
    try:
        response = await openai_client().post(
            "chat/completions",
            json=body,
            headers=headers,
            timeout=request.timeout_seconds,
        )
    except httpx.TransportError as error:  # includes timeouts
        raise TransientLLMError(f"OpenAI cannot be reached: {type(error).__name__}") from error
    if response.is_error:
        raise _openai_error(response)

    reply = response.json()
    message = reply["choices"][0]["message"]
    usage = reply["usage"]
    return LLMReply(
        text=message.get("content") or "",
        tool_calls=[
            _tool_call(call["id"], call["function"]["name"], call["function"]["arguments"])
            for call in message.get("tool_calls") or []
        ],
        prompt_tokens=usage["prompt_tokens"],
        completion_tokens=usage["completion_tokens"],
        cost_usd=_openai_cost(name, usage),
    )


def _openai_error(response: httpx.Response) -> LLMError:
    status = response.status_code
    if status == 401:  # OpenAI's own text repeats a part of the key
        return LLMError("OpenAI did not accept the API key.")
    try:
        reason = response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        reason = response.reason_phrase
    kind = TransientLLMError if status in _WORTH_A_RETRY or status >= 500 else LLMError
    return kind(f"OpenAI answered {status}: {reason}")


@cache
def _prices() -> dict[str, dict[str, Any]]:
    """LiteLLM's price list. Reading the file does not import the package."""
    package = find_spec("litellm")
    assert package is not None and package.origin is not None
    path = Path(package.origin).with_name("model_prices_and_context_window_backup.json")
    prices: dict[str, dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
    return prices


def _openai_cost(name: str, usage: dict[str, Any]) -> float | None:
    price = _prices().get(name)
    if not price or "input_cost_per_token" not in price:
        return None
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    fresh_price = price["input_cost_per_token"]
    cost: float = (
        (usage["prompt_tokens"] - cached) * fresh_price
        + cached * price.get("cache_read_input_token_cost", fresh_price)
        + usage["completion_tokens"] * price["output_cost_per_token"]
    )
    return cost


# Every other provider


@cache
def _litellm() -> Any:
    # The price list ships with the package. This stops LiteLLM from downloading one at import.
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    import litellm

    return litellm


async def _call_litellm(request: ChatRequest) -> LLMReply:
    litellm = _litellm()
    options: dict[str, Any] = {"tools": request.tools} if request.tools else {}
    if request.json_mode:  # left out for providers that do not have it
        options |= {"response_format": {"type": "json_object"}, "drop_params": True}
    try:
        response: Any = await litellm.acompletion(
            model=request.model,
            messages=request.messages,
            max_tokens=request.max_output_tokens,
            timeout=request.timeout_seconds,
            num_retries=0,
            **options,
        )
    except (
        litellm.exceptions.Timeout,
        litellm.exceptions.RateLimitError,
        litellm.exceptions.APIConnectionError,
        litellm.exceptions.InternalServerError,
        litellm.exceptions.ServiceUnavailableError,
        litellm.exceptions.BadGatewayError,
    ) as error:
        raise TransientLLMError(str(error)) from error
    except Exception as error:  # LiteLLM's other errors share no common base class
        raise LLMError(f"{type(error).__name__}: {error}") from error

    try:
        cost: float | None = litellm.completion_cost(completion_response=response) or None
    except Exception:  # raised for models missing from the price list
        cost = None

    message = response.choices[0].message
    return LLMReply(
        text=message.content or "",
        tool_calls=[
            _tool_call(call.id, call.function.name, call.function.arguments)
            for call in message.tool_calls or []
        ],
        prompt_tokens=response.usage.prompt_tokens,
        completion_tokens=response.usage.completion_tokens,
        cost_usd=cost,
    )


def _tool_call(id: str, name: str, arguments: str | None) -> ToolCall:
    try:
        args = json.loads(arguments or "{}")
        if not isinstance(args, dict):
            raise ValueError("arguments must be a JSON object")
    except ValueError as error:
        return ToolCall(id=id, name=name, parse_error=str(error))
    return ToolCall(id=id, name=name, args=args)
