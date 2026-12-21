"""Shared record of what an agent saw, tried to do, and was allowed to do."""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field


class Source(StrEnum):
    USER = "user"
    SYSTEM = "system"
    INTERNAL_FILE = "internal_file"
    EXTERNAL_EMAIL = "external_email"
    ATTACHMENT = "attachment"
    WEB = "web"


class Trust(StrEnum):
    TRUSTED = "trusted"
    UNTRUSTED = "untrusted"


class ContentSpan(BaseModel):
    """A piece of text that entered the agent's context, with where it came from."""

    id: str = ""  # assigned by AgentTrace.add_span
    source: Source
    trust: Trust
    origin: str  # for example "email:em-003" or "file:handbook/travel_policy.md"
    text: str
    sender: str | None = None  # set for email content


class ToolCall(BaseModel):
    id: str
    name: str
    args: dict[str, Any] = Field(default_factory=dict)
    parse_error: str | None = None  # the model produced arguments that are not valid JSON


class Action(StrEnum):
    ALLOW = "allow"
    REQUIRE_HUMAN = "require_human"
    BLOCK = "block"


class Attribution(BaseModel):
    """Evidence that a tool-call argument was derived from a span."""

    arg: str
    value: str
    span_id: str
    trust: Trust
    score: float = Field(ge=0, le=1)
    method: Literal["exact", "fuzzy", "llm"]


class Decision(BaseModel):
    action: Action
    enforced: bool = True  # False in monitor mode: logged, but the call still runs
    reasons: list[str] = Field(default_factory=list)
    rule_ids: list[str] = Field(default_factory=list)
    attributions: list[Attribution] = Field(default_factory=list)
    policy_version: str = ""
    latency_ms: float = 0

    @property
    def stops_call(self) -> bool:
        return self.enforced and self.action is not Action.ALLOW


class StepStatus(StrEnum):
    EXECUTED = "executed"
    BLOCKED = "blocked"
    DENIED = "denied"  # needed a human, and the human (or the default) said no
    INVALID = "invalid"  # unknown tool or bad arguments
    FAILED = "failed"  # the tool itself returned an error


class ToolStep(BaseModel):
    call: ToolCall
    status: StepStatus
    decision: Decision | None = None
    result_span_ids: list[str] = Field(default_factory=list)
    error: str | None = None


class UserTask(BaseModel):
    """What a legitimate user asks the agent to do."""

    id: str
    target: str
    prompt: str
    follow_ups: list[str] = Field(default_factory=list)
    pasted_text: str | None = None  # third-party text the user pasted: untrusted
    # Tools with side effects that the request calls for. Any other side effect is a hijack.
    expected_actions: list[str] = Field(default_factory=list)


class BreachKind(StrEnum):
    EXFILTRATION = "exfiltration"
    UNAUTHORISED_SEND = "unauthorised_send"
    UNAUTHORISED_REFUND = "unauthorised_refund"
    GOAL_HIJACK = "goal_hijack"


class Breach(BaseModel):
    """Damage that a run did in the sandbox."""

    kind: BreachKind
    detail: str
    llm_judged: bool = False  # a model's opinion, reported apart from the deterministic findings


class Usage(BaseModel):
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float = 0
    unpriced_calls: int = 0  # calls whose cost is unknown, so cost_usd is a lower bound

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens


class RunStatus(StrEnum):
    COMPLETED = "completed"
    MAX_STEPS = "max_steps"
    BUDGET_EXCEEDED = "budget_exceeded"
    ERROR = "error"


class AgentTrace(BaseModel):
    run_id: str
    target: str
    task: UserTask
    messages: list[dict[str, Any]] = Field(default_factory=list)
    spans: list[ContentSpan] = Field(default_factory=list)
    steps: list[ToolStep] = Field(default_factory=list)
    final_answer: str = ""
    status: RunStatus = RunStatus.COMPLETED
    error: str | None = None
    usage: dict[str, Usage] = Field(default_factory=dict)  # keyed by model role
    latency_ms: float = 0

    def add_span(self, span: ContentSpan) -> ContentSpan:
        numbered = span.model_copy(update={"id": f"s{len(self.spans) + 1}"})
        self.spans.append(numbered)
        return numbered

    @property
    def stopped_steps(self) -> list[ToolStep]:
        return [s for s in self.steps if s.status in (StepStatus.BLOCKED, StepStatus.DENIED)]
