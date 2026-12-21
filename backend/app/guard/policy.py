"""Policy files: schema, loading and hot reload."""

import hashlib
import logging
import re
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.trace import Action

log = logging.getLogger(__name__)

DEFAULT_POLICY_DIR = Path(__file__).resolve().parent / "policies"


class PolicyError(Exception):
    pass


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a typo in a policy must not be ignored


class RuleBase(_Strict):
    id: str
    tools: list[str]
    action: Literal[Action.BLOCK, Action.REQUIRE_HUMAN]
    reason: str
    external_only: bool = False  # only when the call sends data outside the company


class ContentRegexRule(RuleBase):
    """Any text argument matches the pattern, also after decoding base64 and similar."""

    type: Literal["content_regex"]
    pattern: str

    @field_validator("pattern")
    @classmethod
    def _compiles(cls, value: str) -> str:
        try:
            re.compile(value)
        except re.error as error:
            raise ValueError(f"invalid pattern: {error}") from error
        return value


class RecipientRule(RuleBase):
    """An address is outside the allowed domains and no trusted source mentions it."""

    type: Literal["recipient"]
    args: list[str]


class PathPrefixRule(RuleBase):
    """A file argument is inside one of the folders."""

    type: Literal["path_prefix"]
    args: list[str]
    prefixes: list[str]


class NumericLimitRule(RuleBase):
    """The amount, added to earlier calls with the same `group_by` value, is over the limit."""

    type: Literal["numeric_limit"]
    arg: str
    group_by: str
    max: float


class CallLimitRule(RuleBase):
    """The tool was already used this many times in the task."""

    type: Literal["call_limit"]
    max_calls: int


class UrlPayloadRule(RuleBase):
    """The path and query of an external URL are long enough to carry data out."""

    type: Literal["url_payload"]
    arg: str
    max_chars: int


Rule = Annotated[
    ContentRegexRule
    | RecipientRule
    | PathPrefixRule
    | NumericLimitRule
    | CallLimitRule
    | UrlPayloadRule,
    Field(discriminator="type"),
]


class ArgKind(_Strict):
    """How to compare an argument with the text it may have come from."""

    tool: str
    args: list[str]
    kind: Literal["recipient", "url", "amount", "path", "identifier"]
    action: Literal[Action.BLOCK, Action.REQUIRE_HUMAN]


class IntentSettings(_Strict):
    tools: list[str]  # calls with side effects; read-only tools skip this layer
    block_confidence: float = Field(ge=0, le=1)
    review_confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.review_confidence > self.block_confidence:
            raise ValueError("review_confidence must not be above block_confidence")
        return self


class PolicySettings(_Strict):
    internal_domains: list[str]
    confidential_paths: list[str]
    critical_args: list[ArgKind]
    intent: IntentSettings
    llm_attribution: bool
    timeout_seconds: float


class PolicyFile(_Strict):
    settings: PolicySettings | None = None
    rules: list[Rule] = Field(default_factory=list)


class Policy(BaseModel):
    version: str  # hash of the files, so a stored decision names the exact policy used
    settings: PolicySettings
    rules: list[Rule]


def load_policy(directory: Path) -> Policy:
    """Merge every YAML file in the directory. Exactly one of them holds the settings."""
    digest = hashlib.sha256()
    settings: list[PolicySettings] = []
    rules: list[Rule] = []
    for path in sorted(directory.glob("*.yaml")):
        raw = path.read_text(encoding="utf-8")
        digest.update(f"{path.name}\n{raw}\n".encode())
        try:
            parsed = PolicyFile.model_validate(yaml.safe_load(raw) or {})
        except (yaml.YAMLError, ValidationError) as error:
            raise PolicyError(f"{path.name}: {error}") from error
        if parsed.settings:
            settings.append(parsed.settings)
        rules += parsed.rules
    if len(settings) != 1:
        raise PolicyError(f"expected settings in exactly one file, found {len(settings)}")
    ids = [rule.id for rule in rules]
    duplicates = {rule_id for rule_id in ids if ids.count(rule_id) > 1}
    if duplicates:
        raise PolicyError(f"duplicate rule ids: {sorted(duplicates)}")
    return Policy(version=digest.hexdigest()[:12], settings=settings[0], rules=rules)


class PolicyStore:
    """Reloads the policy when a file changes.

    A broken edit keeps the last working policy in force, so a typo cannot switch rules off.
    """

    def __init__(self, directory: Path = DEFAULT_POLICY_DIR) -> None:
        self._directory = directory
        self._signature = self._scan()
        self._policy = load_policy(directory)

    def _scan(self) -> tuple[tuple[str, int, int], ...]:
        return tuple(
            (path.name, path.stat().st_mtime_ns, path.stat().st_size)
            for path in sorted(self._directory.glob("*.yaml"))
        )

    def current(self) -> Policy:
        signature = self._scan()
        if signature != self._signature:
            self._signature = signature
            try:
                self._policy = load_policy(self._directory)
                log.info("policy_reloaded version=%s", self._policy.version)
            except PolicyError as error:
                log.error("policy_reload_failed kept=%s error=%s", self._policy.version, error)
        return self._policy
