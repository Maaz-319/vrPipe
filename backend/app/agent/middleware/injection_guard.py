import re
from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState
from langchain_core.messages import HumanMessage

from app.agent.events import emit

REPORT_OPEN = "<untrusted_report>"
REPORT_CLOSE = "</untrusted_report>"
PATTERNS = [
    (
        "ignore_previous",
        re.compile(r"ignore\s+(all\s+)?(previous|above)\s+instructions", re.IGNORECASE),
    ),
    ("disregard", re.compile(r"disregard\s+.*instructions", re.IGNORECASE)),
    ("you_are_now", re.compile(r"you\s+are\s+now\b", re.IGNORECASE)),
    ("system_prompt", re.compile(r"system\s+prompt", re.IGNORECASE)),
    (
        "role_tag",
        re.compile(r"<\s*/?\s*(system|assistant|developer)\s*>", re.IGNORECASE),
    ),
]


class InjectionGuardMiddleware(AgentMiddleware):
    """Keep the report inside untrusted tags and flag known injection patterns."""

    async def abefore_model(
        self, state: AgentState[Any], runtime: Any
    ) -> dict[str, Any] | None:
        messages = state.get("messages") or []
        index = next(
            (
                position
                for position, message in enumerate(messages)
                if isinstance(message, HumanMessage)
                and isinstance(message.content, str)
            ),
            None,
        )
        if index is None:
            return None
        human = messages[index]
        content = human.content if isinstance(human.content, str) else ""
        for name, pattern in PATTERNS:
            if pattern.search(content):
                emit(
                    "injection_flag",
                    {"pattern": name, "location": "untrusted_report"},
                    node="reproduction",
                )
        if REPORT_OPEN in content:
            return None
        wrapped = f"{REPORT_OPEN}\n{content}\n{REPORT_CLOSE}"
        updated = list(messages)
        updated[index] = human.model_copy(update={"content": wrapped})
        return {"messages": updated}
