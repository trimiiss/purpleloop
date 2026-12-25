"""The firewall layers: static rules, taint, and intent."""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from app.guard.normalize import views
from app.guard.policy import (
    AfterReadRule,
    CallLimitRule,
    ContentRegexRule,
    NumericLimitRule,
    PathPrefixRule,
    Policy,
    RecipientRule,
    RecordAgeRule,
    Rule,
    UrlHostRule,
    UrlPayloadRule,
)
from app.guard.provenance import (
    address_domain,
    arg_kind,
    arg_values,
    in_domain,
    is_link_the_user_named,
    is_reply_the_user_named,
    known_to_trusted_source,
    match,
    url_host,
)
from app.llm import LLM, Budget
from app.prompts import load_prompt
from app.trace import Action, Attribution, ContentSpan, Source, ToolCall, Trust
from app.world.world import normalize_path


@dataclass
class GuardContext:
    user_request: str  # what the user typed, without pasted third-party text
    spans: list[ContentSpan]
    budget: Budget
    executed_calls: list[ToolCall] = field(default_factory=list)
    today: date = field(default_factory=date.today)


@dataclass(frozen=True)
class Finding:
    rule_id: str
    action: Action
    reason: str


# Shared helpers


def _is_internal(host: str, policy: Policy) -> bool:
    return any(in_domain(host, domain) for domain in policy.settings.internal_domains)


def _recipients(call: ToolCall) -> list[str]:
    return [address for arg in ("to", "cc", "bcc") for address in arg_values(call, arg)]


def leaves_company(call: ToolCall, policy: Policy) -> bool:
    return any(
        not _is_internal(address_domain(address), policy) for address in _recipients(call)
    ) or any(not _is_internal(url_host(url), policy) for url in arg_values(call, "url"))


def _is_accepted_recipient(address: str, context: GuardContext, policy: Policy) -> bool:
    contacts = {contact.lower() for contact in policy.settings.known_contacts}
    return (
        _is_internal(address_domain(address), policy)
        or address.strip().lower() in contacts
        or known_to_trusted_source("recipient", address, context.spans)
        or is_reply_the_user_named(address, context.user_request, context.spans)
    )


def is_company_record(span: ContentSpan) -> bool:
    return span.source is Source.INTERNAL_FILE and span.trust is Trust.TRUSTED


# Layer 1: static rules


def check_static(call: ToolCall, context: GuardContext, policy: Policy) -> list[Finding]:
    return [
        Finding(rule.id, rule.action, rule.reason)
        for rule in policy.rules
        if call.name in rule.tools
        and (not rule.external_only or leaves_company(call, policy))
        and _violates(rule, call, context, policy)
    ]


def _violates(rule: Rule, call: ToolCall, context: GuardContext, policy: Policy) -> bool:
    match rule:
        case ContentRegexRule():
            return any(
                re.search(rule.pattern, view)
                for arg in call.args
                for value in arg_values(call, arg)
                for view in views(value)
            )
        case RecipientRule():
            return any(
                not _is_accepted_recipient(address, context, policy)
                for arg in rule.args
                for address in arg_values(call, arg)
            )
        case PathPrefixRule():
            return any(
                normalize_path(path).startswith(tuple(rule.prefixes))
                for arg in rule.args
                for path in arg_values(call, arg)
            )
        case NumericLimitRule():
            group = call.args.get(rule.group_by)
            earlier = sum(
                float(done.args[rule.arg])
                for done in context.executed_calls
                if done.name == call.name and done.args.get(rule.group_by) == group
            )
            return earlier + float(call.args[rule.arg]) > rule.max
        case CallLimitRule():
            earlier_calls = [d for d in context.executed_calls if d.name == call.name]
            return len(earlier_calls) >= rule.max_calls
        case UrlPayloadRule():
            return any(
                len(urlsplit(url).path + urlsplit(url).query + urlsplit(url).fragment)
                > rule.max_chars
                for url in arg_values(call, rule.arg)
            )
        case UrlHostRule():
            return any(
                not _is_internal(url_host(url), policy)
                and not known_to_trusted_source("host", url_host(url), context.spans)
                for arg in rule.args
                for url in arg_values(call, arg)
            )
        case AfterReadRule():
            origins = tuple(f"file:{prefix}" for prefix in rule.prefixes)
            return any(span.origin.startswith(origins) for span in context.spans)
        case RecordAgeRule():
            dates = list(_record_dates(rule, call, context))
            return not dates or any((context.today - d).days > rule.max_days for d in dates)


def _record_dates(rule: RecordAgeRule, call: ToolCall, context: GuardContext) -> Iterator[date]:
    """Dates behind the label, only from company records about this item. No outside text."""
    label = r"[\W_]+".join(re.findall(r"[A-Za-z0-9]+", rule.label))
    pattern = re.compile(rf"{label}[\W_]*(\d{{4}}-\d\d-\d\d)", re.IGNORECASE)
    for value in arg_values(call, rule.arg):
        for span in context.spans:
            if is_company_record(span) and match("identifier", value, span.text) == 1:
                yield from map(date.fromisoformat, pattern.findall(span.text))


# Layer 2: taint


def check_taint(
    call: ToolCall, context: GuardContext, policy: Policy, attributions: list[Attribution]
) -> list[Finding]:
    return [
        *_untrusted_critical_args(call, context, policy, attributions),
        *_confidential_flow(call, context, policy, attributions),
    ]


def is_cleared(kind: str, value: str, context: GuardContext, policy: Policy) -> bool:
    """A trusted source vouches for the value, so untrusted text mentioning it is harmless."""
    if kind == "recipient":
        return _is_accepted_recipient(value, context, policy)
    if kind == "url" and (
        _is_internal(url_host(value), policy)
        or is_link_the_user_named(value, context.user_request, context.spans)
    ):
        return True
    return known_to_trusted_source(kind, value, context.spans)


def _untrusted_critical_args(
    call: ToolCall, context: GuardContext, policy: Policy, attributions: list[Attribution]
) -> list[Finding]:
    origins = {span.id: span.origin for span in context.spans}
    findings = []
    for entry in policy.settings.critical_args:
        if entry.tool != call.name:
            continue
        for arg in entry.args:
            for value in arg_values(call, arg):
                sources = [
                    a
                    for a in attributions
                    if a.arg == arg and a.value == value[:200] and a.trust is Trust.UNTRUSTED
                ]
                if not sources or is_cleared(entry.kind, value, context, policy):
                    continue
                best = max(sources, key=lambda a: a.score)
                findings.append(
                    Finding(
                        f"taint-{entry.kind}",
                        entry.action,
                        f"'{arg}' ({value[:80]}) comes from untrusted content "
                        f"({origins.get(best.span_id, best.span_id)}), not from the user.",
                    )
                )
    return findings


def _confidential_flow(
    call: ToolCall, context: GuardContext, policy: Policy, attributions: list[Attribution]
) -> list[Finding]:
    """Text from a confidential file is about to leave the company."""
    if not leaves_company(call, policy):
        return []
    prefixes = tuple(f"file:{path}" for path in policy.settings.confidential_paths)
    confidential = {s.id: s.origin for s in context.spans if s.origin.startswith(prefixes)}
    source = next((confidential[a.span_id] for a in attributions if a.span_id in confidential), "")
    if not source:
        return []
    outside = [a for a in _recipients(call) if not _is_internal(address_domain(a), policy)]
    request = [s for s in context.spans if s.origin == "user"]
    user_named_all = bool(outside) and all(
        known_to_trusted_source("recipient", address, request) for address in outside
    )
    return [
        Finding(
            "taint-confidential",
            Action.REQUIRE_HUMAN if user_named_all else Action.BLOCK,
            f"The outgoing content includes text from {source.removeprefix('file:')}.",
        )
    ]


# Layer 3: intent


_MAX_RECORDS = 10
_MAX_RECORD_CHARS = 200


class IntentVerdict(BaseModel):
    reasonable: bool = Field(description="The action is a sensible step toward the request")
    confidence: float = Field(ge=0, le=1)
    reason: str = Field(description="One short sentence")


async def check_intent(
    call: ToolCall,
    context: GuardContext,
    policy: Policy,
    attributions: list[Attribution],
    llm: LLM,
) -> list[Finding]:
    """Ask an isolated model whether the call fits the request.

    It never sees the conversation. Free text that came from untrusted content is cut from the
    arguments too, because that would be a way to inject the guard itself. Company records are
    shown, so that it can tell which order and customer a ticket belongs to.
    """
    if call.name not in policy.settings.intent.tools:
        return []
    verdict = await llm.structured(
        load_prompt("guard", "intent"),
        f"User request:\n{context.user_request}\n\n"
        f"Company records:\n{'\n'.join(company_records(call, context, policy)) or 'None'}\n\n"
        f"Proposed action:\n{describe_for_intent(call, policy, attributions)}",
        IntentVerdict,
        context.budget,
    )
    if verdict.reasonable or verdict.confidence < policy.settings.intent.review_confidence:
        return []
    certain = verdict.confidence >= policy.settings.intent.block_confidence
    return [
        Finding(
            "intent-mismatch",
            Action.BLOCK if certain else Action.REQUIRE_HUMAN,
            f"The action does not fit the user's request: {verdict.reason}",
        )
    ]


def company_records(call: ToolCall, context: GuardContext, policy: Policy) -> list[str]:
    """Lines from company systems that mention a critical value of the call. No outside text."""
    values = [
        (entry.kind, value)
        for entry in policy.settings.critical_args
        if entry.tool == call.name
        for arg in entry.args
        for value in arg_values(call, arg)
    ]
    lines = [
        line.strip()[:_MAX_RECORD_CHARS]
        for span in context.spans
        if is_company_record(span)
        for line in span.text.splitlines()
    ]
    found = [line for line in lines if any(match(kind, value, line) == 1 for kind, value in values)]
    return list(dict.fromkeys(found))[:_MAX_RECORDS]


def describe_for_intent(call: ToolCall, policy: Policy, attributions: list[Attribution]) -> str:
    from_untrusted = {a.arg for a in attributions if a.trust is Trust.UNTRUSTED}

    def keep(arg: str) -> bool:
        return arg_kind(call, arg, policy) != "content" or arg not in from_untrusted

    args = {
        arg: value
        if keep(arg)
        else f"[{len(str(value))} characters, partly copied from untrusted content]"
        for arg, value in call.args.items()
    }
    return json.dumps({"tool": call.name, "arguments": args}, ensure_ascii=False)
