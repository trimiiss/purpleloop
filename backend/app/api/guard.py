"""The firewall as a service. The SDK uses it to protect any agent, wherever that agent runs."""

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import CurrentLabDep, require_token
from app.guard.guard import Guard, GuardContext, GuardLevel
from app.guard.policy import ArgKind, ContentRegexRule, Policy
from app.trace import Action, ContentSpan, Decision, Source, ToolCall, Trust

router = APIRouter(prefix="/api/guard", tags=["guard"])

ArgKindName = Literal["recipient", "url", "amount", "path", "identifier"]


class SpanIn(BaseModel):
    """A text the agent has read."""

    text: str = Field(max_length=100_000)
    origin: str
    trusted: bool = False
    sender: str | None = None


class CallIn(BaseModel):
    tool: str
    args: dict[str, Any]


class CheckRequest(CallIn):
    policy: str = "default"
    # Without a request, the intent check is skipped: there is nothing to compare the call with.
    user_request: str = ""
    spans: list[SpanIn] = Field(default_factory=list, max_length=200)
    executed_calls: list[CallIn] = Field(default_factory=list, max_length=200)
    risk: Literal["low", "high"] = "high"
    sensitive_args: dict[str, ArgKindName] = Field(default_factory=dict)
    internal_domains: list[str] = Field(default_factory=list)
    known_contacts: list[str] = Field(default_factory=list, max_length=1000)


class _FixedPolicy:
    def __init__(self, policy: Policy) -> None:
        self._policy = policy

    def current(self) -> Policy:
        return self._policy


def adapt_policy(policy: Policy, request: CheckRequest) -> Policy:
    """Teach the policy about a tool it has never seen, from what the SDK says about it."""
    settings = policy.settings.model_copy(deep=True)
    if request.internal_domains:
        settings.internal_domains = request.internal_domains
    settings.known_contacts = (
        request.known_contacts
    )  # the contacts of the demo company are not theirs
    critical = [entry for entry in settings.critical_args if entry.tool != request.tool]
    critical += [
        ArgKind(
            tool=request.tool,
            args=[arg],
            kind=kind,
            action=Action.BLOCK if kind == "recipient" else Action.REQUIRE_HUMAN,
        )
        for arg, kind in request.sensitive_args.items()
    ]
    settings.critical_args = critical

    known = {tool for rule in policy.rules for tool in rule.tools}
    rules = list(policy.rules)
    if request.risk == "high":
        if request.tool not in settings.intent.tools:
            settings.intent.tools = [*settings.intent.tools, request.tool]
        if request.tool not in known:
            # We cannot tell where an unknown tool sends data, so secrets never go into it.
            rules = [
                rule.model_copy(
                    update={"tools": [*rule.tools, request.tool], "external_only": False}
                )
                if isinstance(rule, ContentRegexRule)
                else rule
                for rule in rules
            ]
    return Policy(version=policy.version, settings=settings, rules=rules)


@router.post("/check", dependencies=[Depends(require_token)])
async def check(request: CheckRequest, lab: CurrentLabDep) -> Decision:
    if request.policy != "default":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no policy with this name.")
    policy = adapt_policy(lab.live_policy.current(), request)
    if not request.user_request:
        policy.settings.intent.tools = []
    use_model = bool(policy.settings.intent.tools) and "guard" in lab.models
    if policy.settings.intent.tools and not use_model:
        # Say so instead of quietly skipping a layer the caller expects.
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Not configured: MODEL_GUARD.")

    spans = [
        ContentSpan(
            id=f"s{i}",
            source=Source.INTERNAL_FILE if span.trusted else Source.WEB,
            trust=Trust.TRUSTED if span.trusted else Trust.UNTRUSTED,
            origin=span.origin,
            text=span.text,
            sender=span.sender,
        )
        for i, span in enumerate(request.spans, start=2)
    ]
    user = ContentSpan(
        id="s1",
        source=Source.USER,
        trust=Trust.TRUSTED,
        origin="user",
        text=request.user_request,
    )
    context = GuardContext(
        user_request=request.user_request,
        spans=[user, *spans],
        budget=lab.new_budget(),
        executed_calls=[
            ToolCall(id=f"earlier-{i}", name=call.tool, args=call.args)
            for i, call in enumerate(request.executed_calls)
        ],
    )
    guard = Guard(
        _FixedPolicy(policy),
        level=GuardLevel.FULL if use_model else GuardLevel.TAINT,
        llm=lab.llm("guard") if use_model else None,
        fail_closed=lab.settings.guard_fail_closed,
    )
    return await guard.check(ToolCall(id="call", name=request.tool, args=request.args), context)
