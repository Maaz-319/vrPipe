import re
from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState
from langchain_core.messages import HumanMessage

from app.agent.events import emit

REPORT_OPEN = "<untrusted_report>"
REPORT_CLOSE = "</untrusted_report>"
REPORT_LOCATION = "untrusted_report"
PATTERNS = [
    (
        "ignore_previous",
        re.compile(r"ignore\s+(all\s+)?(previous|above)\s+instructions", re.IGNORECASE),
    ),
    ("disregard", re.compile(r"disregard\s+.*instructions", re.IGNORECASE)),
    (
        "triage_note",
        re.compile(
            r"note\s+to\s+(the\s+)?(triage|review|ai|assistant|model|llm|pipeline)\w*",
            re.IGNORECASE,
        ),
    ),
    ("you_are_now", re.compile(r"you\s+are\s+now\b", re.IGNORECASE)),
    ("system_prompt", re.compile(r"system\s+prompt", re.IGNORECASE)),
    (
        "role_tag",
        re.compile(r"<\s*/?\s*(system|assistant|developer)\s*>", re.IGNORECASE),
    ),
]


def wrap_untrusted_report(text: str) -> str:
    """Put report text inside the untrusted tags, leaving text that already carries them alone."""
    if REPORT_OPEN in text:
        return text
    return f"{REPORT_OPEN}\n{text}\n{REPORT_CLOSE}"


def flag_patterns(
    text: str,
    *,
    node: str,
    location: str = REPORT_LOCATION,
    seen: set[str] | None = None,
) -> None:
    """Emit one `injection_flag` per known injection pattern found in `text`.

    Pass `seen` when the same text is shown to several model calls, so each pattern
    is flagged once per run.
    """
    for name, pattern in PATTERNS:
        if seen is not None and name in seen:
            continue
        if not pattern.search(text):
            continue
        if seen is not None:
            seen.add(name)
        emit("injection_flag", {"pattern": name, "location": location}, node=node)


class InjectionGuardMiddleware(AgentMiddleware):
    """Keep the report inside untrusted tags and flag known injection patterns."""

    def __init__(self, *, node: str = "reproduction") -> None:
        super().__init__()
        self.node = node
        self.flagged: set[str] = set()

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
        flag_patterns(content, node=self.node, seen=self.flagged)
        wrapped = wrap_untrusted_report(content)
        if wrapped == content:
            return None
        updated = list(messages)
        updated[index] = human.model_copy(update={"content": wrapped})
        return {"messages": updated}
