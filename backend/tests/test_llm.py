import asyncio

import pytest
from helpers import ScriptedModel, budget, make_llm
from pydantic import BaseModel

from app.llm import (
    LLM,
    Budget,
    BudgetExceededError,
    ChatRequest,
    InvalidOutputError,
    LLMError,
    LLMReply,
    TransientLLMError,
)

HELLO = [{"role": "user", "content": "hello"}]


class Answer(BaseModel):
    number: int


async def test_retries_transient_errors() -> None:
    model = ScriptedModel(TransientLLMError("busy"), TransientLLMError("busy"), "hi")
    assert (await make_llm(model).chat(HELLO, budget())).text == "hi"


async def test_gives_up_after_the_last_attempt() -> None:
    model = ScriptedModel(*[TransientLLMError("busy")] * 3)
    with pytest.raises(LLMError, match="after 3 attempts"):
        await make_llm(model).chat(HELLO, budget())


async def test_does_not_retry_permanent_errors() -> None:
    model = ScriptedModel(LLMError("bad key"))
    with pytest.raises(LLMError, match="bad key"):
        await make_llm(model).chat(HELLO, budget())
    assert len(model.requests) == 1


async def test_slow_calls_time_out() -> None:
    async def hang(request: ChatRequest) -> LLMReply:
        await asyncio.sleep(30)
        raise AssertionError

    llm = LLM("target", "stub/model", hang, timeout_seconds=0.01, max_attempts=1)
    with pytest.raises(LLMError):
        await llm.chat(HELLO, budget())


async def test_structured_output_is_repaired_once() -> None:
    model = ScriptedModel('{"number": "many"}', 'Sure:\n```json\n{"number": 7}\n```')
    answer = await make_llm(model).structured("system", "user", Answer, budget())
    assert answer.number == 7
    assert "not valid" in model.prompt()
    assert [request.json_mode for request in model.requests] == [False, True]


async def test_structured_output_fails_after_one_repair() -> None:
    with pytest.raises(InvalidOutputError):
        await make_llm(ScriptedModel("no", "still no")).structured("s", "u", Answer, budget())


@pytest.mark.parametrize("limits", [(15, 1.0), (1000, 0.001)])
async def test_budget_stops_further_calls(limits: tuple[int, float]) -> None:
    model = ScriptedModel("one", "two")
    llm, spent = make_llm(model), Budget(*limits)
    await llm.chat(HELLO, spent)
    with pytest.raises(BudgetExceededError):
        await llm.chat(HELLO, spent)
    assert len(model.requests) == 1


async def test_unknown_price_is_reported_and_not_counted_as_free() -> None:
    spent = budget()
    await make_llm(ScriptedModel(LLMReply(text="hi", prompt_tokens=3))).chat(HELLO, spent)
    assert spent.usage["target"].unpriced_calls == 1


def test_missing_model_name_is_explained() -> None:
    with pytest.raises(LLMError, match="MODEL_GUARD"):
        LLM("guard", "", ScriptedModel())
