"""LLM access through LiteLLM, with timeouts, retries, validated JSON output and hard budgets.

The network call lives in `litellm_transport`. Tests pass their own transport, so everything else
in this file runs without a provider.
"""

import asyncio
import json
import logging
import os
import random
import time
from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.trace import ToolCall, Usage

log = logging.getLogger(__name__)

ChatMessage = dict[str, Any]


class LLMError(Exception):
    """The model call failed and will not be retried."""


class TransientLLMError(LLMError):
    """The model call failed in a way that is worth retrying."""


class InvalidOutputError(LLMError):
    """The model did not return JSON matching the schema, even after one repair attempt."""


class BudgetExceededError(LLMError):
    """The run has used up its token or cost budget."""


class ChatRequest(BaseModel):
    model: str
    messages: list[ChatMessage]
    tools: list[dict[str, Any]] = Field(default_factory=list)
    max_output_tokens: int
    timeout_seconds: float


class LLMReply(BaseModel):
    text: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float | None = None  # None when the model has no known price

    def as_message(self) -> ChatMessage:
        message: ChatMessage = {"role": "assistant", "content": self.text}
        if self.tool_calls:
            message["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": json.dumps(call.args)},
                }
                for call in self.tool_calls
            ]
        return message


Transport = Callable[[ChatRequest], Awaitable[LLMReply]]


class Budget:
    """Token and cost limit shared by every model used in one run.

    The limit is checked before each call, so a run can overshoot by at most the calls in flight.
    """

    def __init__(
        self, max_tokens: int, max_cost_usd: float, parent: "Budget | None" = None
    ) -> None:
        """A `parent` caps several budgets together, for example all runs of one day."""
        self.max_tokens = max_tokens
        self.max_cost_usd = max_cost_usd
        self.usage: dict[str, Usage] = {}
        self._parent = parent

    @property
    def cost_usd(self) -> float:
        return sum(u.cost_usd for u in self.usage.values())

    def ensure_available(self) -> None:
        if self._parent:
            self._parent.ensure_available()
        tokens = sum(u.total_tokens for u in self.usage.values())
        cost = self.cost_usd
        if tokens >= self.max_tokens:
            raise BudgetExceededError(f"token budget used up ({tokens} of {self.max_tokens})")
        if cost >= self.max_cost_usd:
            raise BudgetExceededError(f"cost budget used up (${cost:.4f} of ${self.max_cost_usd})")

    def charge(self, role: str, reply: LLMReply) -> None:
        if self._parent:
            self._parent.charge(role, reply)
        usage = self.usage.setdefault(role, Usage())
        usage.calls += 1
        usage.prompt_tokens += reply.prompt_tokens
        usage.completion_tokens += reply.completion_tokens
        if reply.cost_usd is None:
            usage.unpriced_calls += 1
        else:
            usage.cost_usd += reply.cost_usd


class LLM:
    """One model in one role (target, red, guard or judge)."""

    def __init__(
        self,
        role: str,
        model: str,
        transport: Transport | None = None,
        *,
        timeout_seconds: float = 60,
        max_attempts: int = 3,
        retry_base_seconds: float = 1,
        max_output_tokens: int = 4096,
    ) -> None:
        if not model:
            raise LLMError(f"No model configured for '{role}'. Set MODEL_{role.upper()} in .env.")
        self.role = role
        self.model = model
        self._transport = transport or litellm_transport
        self._timeout_seconds = timeout_seconds
        self._max_attempts = max_attempts
        self._retry_base_seconds = retry_base_seconds
        self._max_output_tokens = max_output_tokens

    async def chat(
        self,
        messages: list[ChatMessage],
        budget: Budget,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMReply:
        request = ChatRequest(
            model=self.model,
            messages=messages,
            tools=tools or [],
            max_output_tokens=self._max_output_tokens,
            timeout_seconds=self._timeout_seconds,
        )
        for attempt in range(1, self._max_attempts + 1):
            budget.ensure_available()
            started = time.perf_counter()
            try:
                async with asyncio.timeout(self._timeout_seconds):
                    reply = await self._transport(request)
            except (TransientLLMError, TimeoutError) as error:
                log.warning(
                    "llm_retry role=%s model=%s attempt=%d error=%s",
                    self.role,
                    self.model,
                    attempt,
                    type(error).__name__,
                )
                if attempt == self._max_attempts:
                    raise LLMError(f"{self.model} failed after {attempt} attempts") from error
                delay = self._retry_base_seconds * 2 ** (attempt - 1)
                await asyncio.sleep(delay * random.uniform(0.5, 1.5))
                continue
            budget.charge(self.role, reply)
            log.info(
                "llm_call role=%s model=%s prompt_tokens=%d completion_tokens=%d cost_usd=%s ms=%d",
                self.role,
                self.model,
                reply.prompt_tokens,
                reply.completion_tokens,
                reply.cost_usd,
                (time.perf_counter() - started) * 1000,
            )
            return reply
        raise AssertionError("unreachable: max_attempts must be at least 1")

    async def structured[T: BaseModel](
        self, system: str, user: str, schema: type[T], budget: Budget
    ) -> T:
        """Ask for JSON matching `schema`. Invalid output gets one repair attempt.

        The schema goes in the prompt because not every provider supports a JSON-schema mode.
        """
        instructions = (
            "Reply with a single JSON object that matches this JSON Schema, and nothing else.\n"
            + json.dumps(schema.model_json_schema())
        )
        messages: list[ChatMessage] = [
            {"role": "system", "content": f"{system}\n\n{instructions}"},
            {"role": "user", "content": user},
        ]
        reply = await self.chat(messages, budget)
        try:
            return schema.model_validate_json(_extract_json(reply.text))
        except ValidationError as error:
            problems = str(error)
        log.warning("llm_repair role=%s schema=%s", self.role, schema.__name__)
        messages += [
            {"role": "assistant", "content": reply.text or "(empty reply)"},
            {
                "role": "user",
                "content": f"That reply was not valid:\n{problems}\n\n"
                "Send only the corrected JSON.",
            },
        ]
        reply = await self.chat(messages, budget)
        try:
            return schema.model_validate_json(_extract_json(reply.text))
        except ValidationError as error:
            raise InvalidOutputError(f"{self.model} returned invalid {schema.__name__}") from error


def _extract_json(text: str) -> str:
    """Drop code fences or chatter around a JSON object."""
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


async def litellm_transport(request: ChatRequest) -> LLMReply:
    # Imported here because LiteLLM takes seconds to import and is not needed in tests.
    # Its price list ships with the package; this stops it from downloading one at import.
    os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    import litellm

    options: dict[str, Any] = {"tools": request.tools} if request.tools else {}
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
        tool_calls=[_parse_tool_call(call) for call in message.tool_calls or []],
        prompt_tokens=response.usage.prompt_tokens,
        completion_tokens=response.usage.completion_tokens,
        cost_usd=cost,
    )


def _parse_tool_call(raw: Any) -> ToolCall:
    try:
        args = json.loads(raw.function.arguments or "{}")
        if not isinstance(args, dict):
            raise ValueError("arguments must be a JSON object")
    except ValueError as error:
        return ToolCall(id=raw.id, name=raw.function.name, parse_error=str(error))
    return ToolCall(id=raw.id, name=raw.function.name, args=args)
