"""The spending limit for one day, shared by all servers through the database."""

from datetime import UTC, datetime

from app.config import Settings
from app.db.repositories import Repository
from app.llm import BudgetExceededError, ChatRequest, LLMReply, Transport


class DailyLimit:
    """A model transport that counts every call, and refuses new ones once the day is used up.

    It looks before each call, so the calls in flight can go a little over the limit.
    """

    def __init__(self, transport: Transport, repository: Repository, settings: Settings) -> None:
        self._transport = transport
        self._repository = repository
        self._settings = settings

    async def __call__(self, request: ChatRequest) -> LLMReply:
        midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        tokens, cost_usd = await self._repository.used_since(midnight)
        limits = self._settings
        if tokens >= limits.daily_max_tokens or cost_usd >= limits.daily_max_cost_usd:
            raise BudgetExceededError(
                "The daily limit for AI model calls is used up. It starts again at midnight UTC."
            )
        reply = await self._transport(request)
        await self._repository.add_model_call(
            request.model, reply.prompt_tokens + reply.completion_tokens, reply.cost_usd
        )
        return reply
