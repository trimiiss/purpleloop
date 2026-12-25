"""Talks to the Inoculate API and keeps track of what the agent has read."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

import httpx

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Decision:
    action: str  # "allow", "require_human" or "block"
    reasons: list[str] = field(default_factory=list)
    rule_ids: list[str] = field(default_factory=list)

    @property
    def allowed(self) -> bool:
        return self.action == "allow"


@dataclass
class Task:
    """One user request, with everything the agent read and did while working on it."""

    user_request: str
    spans: list[dict[str, Any]] = field(default_factory=list)
    executed_calls: list[dict[str, Any]] = field(default_factory=list)

    def add_content(
        self, text: str, origin: str, *, trusted: bool = False, sender: str | None = None
    ) -> str:
        """Record text that enters the agent's context. Returns the text, so calls can be nested.

        Everything counts as untrusted unless you say otherwise. Only mark text as trusted when
        nobody outside your organisation can write it.
        """
        self.spans.append({"text": text, "origin": origin, "trusted": trusted, "sender": sender})
        return text


_current_task: ContextVar[Task | None] = ContextVar("inoculate_task", default=None)


class Guard:
    def __init__(
        self,
        client: httpx.Client,
        *,
        policy: str = "default",
        internal_domains: list[str] | None = None,
        known_contacts: list[str] | None = None,
        fail_closed: bool = True,
    ) -> None:
        self._client = client
        self._policy = policy
        self._internal_domains = internal_domains or []
        self._known_contacts = known_contacts or []
        self._fail_closed = fail_closed

    @classmethod
    def from_url(
        cls,
        url: str,
        policy: str = "default",
        *,
        token: str | None = None,
        internal_domains: list[str] | None = None,
        known_contacts: list[str] | None = None,
        fail_closed: bool = True,
        timeout_seconds: float = 35,
    ) -> "Guard":
        """`internal_domains` are the domains your own organisation sends email and links to.

        `known_contacts` are addresses outside of it that the agent may write to unasked.
        """
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        client = httpx.Client(base_url=url, headers=headers, timeout=timeout_seconds)
        return cls(
            client,
            policy=policy,
            internal_domains=internal_domains,
            known_contacts=known_contacts,
            fail_closed=fail_closed,
        )

    @contextmanager
    def task(self, user_request: str) -> Iterator[Task]:
        """Wrap the work on one user request, so the guard can compare calls with it."""
        task = Task(user_request)
        previous = _current_task.set(task)
        try:
            yield task
        finally:
            _current_task.reset(previous)

    @property
    def current_task(self) -> Task | None:
        return _current_task.get()

    def check(
        self,
        tool: str,
        args: dict[str, Any],
        *,
        risk: str = "high",
        sensitive_args: dict[str, str] | None = None,
    ) -> Decision:
        """Ask the firewall about one call. Never raises: a failure becomes a decision too.

        Outside of `task()` the firewall only sees the call itself, so it can apply its fixed
        rules but cannot tell where the arguments came from or what the user wanted.
        """
        task = _current_task.get() or Task("")
        body = {
            "tool": tool,
            "args": args,
            "policy": self._policy,
            "user_request": task.user_request,
            "spans": task.spans,
            "executed_calls": task.executed_calls,
            "risk": risk,
            "sensitive_args": sensitive_args or {},
            "internal_domains": self._internal_domains,
            "known_contacts": self._known_contacts,
        }
        try:
            response = self._client.post("/api/guard/check", json=body)
            response.raise_for_status()
            data = response.json()
            return Decision(data["action"], data["reasons"], data["rule_ids"])
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            log.error("guard_unavailable tool=%s error=%s", tool, error)
            if not self._fail_closed:
                return Decision("allow", ["The firewall could not be reached."], ["guard-error"])
            return Decision(
                "block",
                ["The firewall could not be reached, so the call is blocked."],
                ["guard-error"],
            )

    def record_execution(self, tool: str, args: dict[str, Any]) -> None:
        """Tell the guard that a call ran, for limits that count or add up calls."""
        if task := _current_task.get():
            task.executed_calls.append({"tool": tool, "args": args})
