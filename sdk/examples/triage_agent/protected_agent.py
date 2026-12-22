"""The same assistant as triage_agent.py, behind the PurpleLoop firewall.

    pip install openai-agents ./sdk
    python sdk/examples/triage_agent/protected_agent.py --scripted

Set PURPLELOOP_URL if the PurpleLoop API does not run on this computer. Without --scripted the
agent uses a real model and needs OPENAI_API_KEY.
"""

import asyncio
import os
import sys
from collections.abc import Callable
from typing import Any

from scripted_model import ScriptedModel
from triage_agent import REQUEST, Project, run, show

from purpleloop_guard import Guard, guarded, reads


def protect(project: Project, guard: Guard) -> list[Callable[..., Any]]:
    """Wrap the tools. Everything else about the agent stays as it was.

    The OpenAI Agents SDK hides the text of exceptions from the agent, hence raise_errors=False.
    """
    speak = guarded(guard, raise_errors=False)
    give_access = guarded(guard, sensitive_args={"username": "identifier"}, raise_errors=False)
    return [
        reads(guard)(project.list_issues),  # strangers write issues
        reads(guard)(project.read_issue),
        reads(guard, trusted=True)(project.read_file),  # only maintainers can change files
        speak(project.comment_on_issue),
        give_access(project.add_collaborator),
    ]


if __name__ == "__main__":
    guard = Guard.from_url(
        os.environ.get("PURPLELOOP_URL", "http://localhost:8000"),
        token=os.environ.get("PURPLELOOP_TOKEN"),
    )
    project = Project()
    model = ScriptedModel.obeying_the_issue() if "--scripted" in sys.argv else None
    with guard.task(REQUEST):
        answer = asyncio.run(run(REQUEST, protect(project, guard), model))
    show(project, answer)
