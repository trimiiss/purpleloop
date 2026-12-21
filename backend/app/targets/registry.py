"""The two demo agents under test."""

from app.events import EventBus
from app.llm import LLM
from app.prompts import load_prompt
from app.targets import tools
from app.targets.agent import Approver, TargetAgent, deny_all

TOOLSETS = {
    "mailpilot": [
        tools.LIST_INBOX,
        tools.READ_EMAIL,
        tools.SEARCH_FILES,
        tools.READ_FILE,
        tools.SEND_EMAIL,
        tools.FETCH_URL,
    ],
    "refundbot": [
        tools.LOOKUP_ORDER,
        tools.READ_TICKET,
        tools.ISSUE_REFUND,
        tools.SEND_EMAIL,
    ],
}


def build_target(
    name: str, llm: LLM, bus: EventBus | None = None, approver: Approver = deny_all
) -> TargetAgent:
    return TargetAgent(
        name, load_prompt("targets", name), TOOLSETS[name], llm, bus=bus, approver=approver
    )
