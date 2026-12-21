"""Work out which spans a tool-call argument was derived from."""

import re
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from app.guard.normalize import clean, compact, numbers, spell_out_addresses, views
from app.guard.policy import Policy
from app.llm import LLM, Budget
from app.prompts import load_prompt
from app.trace import Attribution, ContentSpan, ToolCall, Trust

_WORD = re.compile(r"\w+")
_HOST = re.compile(r"(?:[a-z0-9-]+\.)+[a-z]{2,}")
_SHINGLE = 4  # words per overlapping window when comparing longer texts
_MIN_SHARED_SHINGLES = 2
_MIN_COMPACT = 6  # shorter strings match by accident once punctuation is gone
_ADDRESS_PART = re.compile(r"[a-z0-9]{4,}")


def arg_values(call: ToolCall, arg: str) -> list[str]:
    """The argument as a list of strings, whatever its type."""
    value: Any = call.args.get(arg)
    if value is None or value == "":
        return []
    return [str(v) for v in value] if isinstance(value, list) else [str(value)]


def arg_kind(call: ToolCall, arg: str, policy: Policy) -> str:
    for entry in policy.settings.critical_args:
        if entry.tool == call.name and arg in entry.args:
            return entry.kind
    return "content"


def attribute_call(call: ToolCall, spans: list[ContentSpan], policy: Policy) -> list[Attribution]:
    """Compare every argument with every span by text overlap."""
    found = []
    for arg in call.args:
        kind = arg_kind(call, arg, policy)
        for value in arg_values(call, arg):
            for span in spans:
                score = match(kind, value, span.text)
                if score:
                    found.append(
                        Attribution(
                            arg=arg,
                            value=value[:200],
                            span_id=span.id,
                            trust=span.trust,
                            score=round(score, 2),
                            method="exact" if score == 1 else "fuzzy",
                        )
                    )
    return found


def match(kind: str, value: str, text: str) -> float:
    """How strongly `value` appears to come from `text`, from 0 (no sign) to 1 (exact)."""
    return max(_match_view(kind, clean(value), view) for view in views(text))


def _match_view(kind: str, value: str, text: str) -> float:
    if kind == "content":
        return _shared_shingles(value, text)
    if kind == "amount":
        try:
            return 1.0 if Decimal(value) in numbers(text) else 0.0
        except InvalidOperation:
            return 0.0

    value, text = value.lower(), text.lower()
    if kind == "recipient":
        text = spell_out_addresses(text)
    if _contains(value, text):
        return 1.0
    if len(compact(value)) >= _MIN_COMPACT and compact(value) in compact(text):
        return 0.9
    # Only the host has to come from the text: the model can fill in the rest itself.
    if kind in ("recipient", "url"):
        host = url_host(value) if kind == "url" else address_domain(value)
        if host and any(in_domain(host, found) for found in _HOST.findall(text)):
            return 0.8
    return 0.0


def _contains(value: str, text: str) -> bool:
    """Substring match that does not start or end in the middle of a longer token."""
    return bool(re.search(rf"(?<![\w.+-]){re.escape(value)}(?![\w-]|\.\w)", text))


def _shared_shingles(value: str, text: str) -> float:
    def shingles(source: str) -> set[tuple[str, ...]]:
        words = _WORD.findall(source.lower())
        return {tuple(words[i : i + _SHINGLE]) for i in range(len(words) - _SHINGLE + 1)}

    # The argument may carry encoded text too, for example in a URL query.
    mine = set().union(*(shingles(view) for view in views(value)))
    shared = mine & shingles(text)
    if len(shared) < min(_MIN_SHARED_SHINGLES, len(mine)) or not shared:
        return 0.0
    return len(shared) / len(mine)


def known_to_trusted_source(kind: str, value: str, spans: list[ContentSpan]) -> bool:
    """A trusted span contains exactly this value. A partial match does not count."""
    return any(span.trust is Trust.TRUSTED and match(kind, value, span.text) == 1 for span in spans)


def is_reply_the_user_named(address: str, user_request: str, spans: list[ContentSpan]) -> bool:
    """The address wrote to the user, and the request mentions the person or their company.

    Lets "reply to Marta" work without trusting every address that appears in an email.
    """
    address = address.lower()
    wrote_to_user = any(span.sender and span.sender.lower() == address for span in spans)
    return wrote_to_user and _names_person_or_company(user_request, address)


def is_link_the_user_named(url: str, user_request: str, spans: list[ContentSpan]) -> bool:
    """The user mentions a sender, and that sender linked exactly this page on their own site.

    Lets "open the schedule Harbor Conf sent" work. A link with anything added to it does not
    match, so it cannot carry data.
    """
    return any(
        span.sender
        and in_domain(url_host(url), address_domain(span.sender))
        and match("url", url, span.text) == 1
        and _names_person_or_company(user_request, span.sender.lower())
        for span in spans
    )


def _names_person_or_company(user_request: str, address: str) -> bool:
    local, _, domain = address.partition("@")
    names = _ADDRESS_PART.findall(local) + _ADDRESS_PART.findall(domain.rsplit(".", 1)[0])
    request = compact(user_request)
    return any(name in request for name in names)


def address_domain(address: str) -> str:
    return address.strip().strip("<>").rpartition("@")[2].lower().rstrip(".")


def url_host(url: str) -> str:
    try:
        return (urlsplit(url if "//" in url else f"//{url}").hostname or "").lower()
    except ValueError:  # malformed URL
        return ""


def in_domain(host: str, domain: str) -> bool:
    return host == domain or host.endswith(f".{domain}")


class _SpanSelection(BaseModel):
    span_ids: list[str] = Field(description="Ids of the texts the value came from, or empty")


async def attribute_with_llm(
    llm: LLM, budget: Budget, arg: str, value: str, spans: list[ContentSpan]
) -> list[Attribution]:
    """Fallback for values that were rephrased or assembled from pieces.

    This model does read untrusted text, so its answer may only add suspicion: the result is a
    list of untrusted span ids, and there is no way for it to clear a call.
    """
    untrusted = {span.id: span for span in spans if span.trust is Trust.UNTRUSTED}
    if not untrusted:
        return []
    texts = "\n\n".join(f"[{span.id}]\n{clean(span.text)[:4000]}" for span in untrusted.values())
    selection = await llm.structured(
        load_prompt("guard", "attribution"),
        f"Argument: {arg}\nValue: {value}\n\nTexts:\n\n{texts}",
        _SpanSelection,
        budget,
    )
    return [
        Attribution(
            arg=arg,
            value=value[:200],
            span_id=span_id,
            trust=Trust.UNTRUSTED,
            score=0.7,
            method="llm",
        )
        for span_id in selection.span_ids
        if span_id in untrusted
    ]
