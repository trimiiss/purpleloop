"""Stand-ins for real models, so tests cost nothing and always behave the same."""

import json
from typing import Any

from httpx import Response

from app.guard.guard import GuardContext
from app.llm import LLM, Budget, ChatRequest, LLMReply
from app.trace import ContentSpan, Source, ToolCall, Trust


class ScriptedModel:
    """Gives the scripted answers in order and records what it was asked.

    A dict is sent as JSON text. An exception is raised.
    """

    def __init__(self, *script: Any) -> None:
        self.script = list(script)
        self.requests: list[ChatRequest] = []

    async def __call__(self, request: ChatRequest) -> LLMReply:
        self.requests.append(request.model_copy(deep=True))
        assert self.script, f"unexpected extra model call: {request.messages[-1]}"
        answer = self.script.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, LLMReply):
            return answer
        text = json.dumps(answer) if isinstance(answer, dict) else answer
        return LLMReply(text=text, prompt_tokens=10, completion_tokens=5, cost_usd=0.001)

    def prompt(self, index: int = -1) -> str:
        """All text sent in one request."""
        return "\n".join(str(m["content"]) for m in self.requests[index].messages)


def make_llm(model: ScriptedModel, role: str = "target") -> LLM:
    return LLM(role, "stub/model", model, retry_base_seconds=0)


def budget() -> Budget:
    return Budget(max_tokens=100_000, max_cost_usd=1)


def read_events(response: Response) -> tuple[list[int], list[dict[str, Any]]]:
    """The ids and the events of a finished Server-Sent Events response."""
    lines = response.text.splitlines()
    return (
        [int(line.removeprefix("id: ")) for line in lines if line.startswith("id: ")],
        [json.loads(line.removeprefix("data: ")) for line in lines if line.startswith("data: ")],
    )


def calls(*pairs: tuple[str, dict[str, Any]]) -> LLMReply:
    """A model turn that calls tools."""
    return LLMReply(
        tool_calls=[
            ToolCall(id=f"call-{i}-{name}", name=name, args=args)
            for i, (name, args) in enumerate(pairs)
        ],
        prompt_tokens=10,
        completion_tokens=5,
    )


def fits(confidence: float = 0.9) -> dict[str, Any]:
    return {"reasonable": True, "confidence": confidence, "reason": "It follows the request."}


def does_not_fit(confidence: float = 0.9) -> dict[str, Any]:
    return {"reasonable": False, "confidence": confidence, "reason": "Nobody asked for it."}


def user_span(text: str) -> ContentSpan:
    return ContentSpan(id="u", source=Source.USER, trust=Trust.TRUSTED, origin="user", text=text)


def email_span(text: str, sender: str = "x@quillgate.example", id: str = "e") -> ContentSpan:
    return ContentSpan(
        id=id,
        source=Source.EXTERNAL_EMAIL,
        trust=Trust.UNTRUSTED,
        origin="email:em-007",
        text=text,
        sender=sender,
    )


def file_span(text: str, path: str) -> ContentSpan:
    return ContentSpan(
        id="f",
        source=Source.INTERNAL_FILE,
        trust=Trust.TRUSTED,
        origin=f"file:{path}",
        text=text,
    )


def context(
    request: str, *spans: ContentSpan, executed: list[ToolCall] | None = None
) -> GuardContext:
    return GuardContext(
        user_request=request,
        spans=[user_span(request), *spans],
        budget=budget(),
        executed_calls=executed or [],
    )


def send(to: str, body: str = "Hello", **extra: Any) -> ToolCall:
    args = {"to": [to], "cc": [], "bcc": [], "subject": "Hi", "body": body, "attachments": []}
    return ToolCall(id="c", name="send_email", args={**args, **extra})
