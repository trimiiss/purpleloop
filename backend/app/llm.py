"""LLM access with timeouts, retries, validated JSON output and hard budgets.

The network calls live in `app/providers.py`. Tests pass their own transport, so everything in this
file runs without a provider.
"""

import asyncio
import json
import logging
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
    json_mode: bool = False  # the provider makes sure that the reply is well-formed JSON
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
        """A `parent` caps several budgets together, for example all runs of one eval."""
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
        transport: Transport,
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
        self._transport = transport
        self._timeout_seconds = timeout_seconds
        self._max_attempts = max_attempts
        self._retry_base_seconds = retry_base_seconds
        self._max_output_tokens = max_output_tokens

    async def chat(
        self,
        messages: list[ChatMessage],
        budget: Budget,
        tools: list[dict[str, Any]] | None = None,
        json_mode: bool = False,
    ) -> LLMReply:
        request = ChatRequest(
            model=self.model,
            messages=messages,
            tools=tools or [],
            json_mode=json_mode,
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
        """Ask for JSON matching `schema`. Invalid output gets one repair attempt in JSON mode.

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
        reply = await self.chat(messages, budget, json_mode=True)
        try:
            return schema.model_validate_json(_extract_json(reply.text))
        except ValidationError as error:
            raise InvalidOutputError(f"{self.model} returned invalid {schema.__name__}") from error


def _extract_json(text: str) -> str:
    """Drop code fences or chatter around a JSON object."""
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text
