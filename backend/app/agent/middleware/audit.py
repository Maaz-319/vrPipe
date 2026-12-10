import json
from collections.abc import Awaitable, Callable
from typing import Any

from langchain.agents.middleware import AgentMiddleware, AgentState, ToolCallRequest
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import Command

from app.agent.events import emit

PREVIEW_CHARS = 300


class AuditMiddleware(AgentMiddleware):
    """Emit tool_call, tool_result and llm_call events for the inner agent."""

    async def awrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command[Any]]],
    ) -> ToolMessage | Command[Any]:
        name = request.tool.name if request.tool else request.tool_call["name"]
        args = request.tool_call.get("args") or {}
        emit(
            "tool_call",
            {"tool": name, "args_preview": _preview(args)},
            node="reproduction",
        )
        response = await handler(request)
        emit(
            "tool_result",
            {"tool": name, "ok": _ok(response), "summary": _summary(response)},
            node="reproduction",
        )
        return response

    async def aafter_model(
        self, state: AgentState[Any], runtime: Any
    ) -> dict[str, Any] | None:
        messages = state.get("messages") or []
        if not messages or not isinstance(messages[-1], AIMessage):
            return None
        message = messages[-1]
        usage = message.usage_metadata or {}
        emit(
            "llm_call",
            {
                "tier": "large",
                "model": message.response_metadata.get("model_name") or "",
                "tokens_in": usage.get("input_tokens", 0),
                "tokens_out": usage.get("output_tokens", 0),
                "latency_ms": 0,
                "langsmith_run_url": None,
            },
            node="reproduction",
        )
        return None


def _preview(args: dict[str, Any]) -> str:
    return json.dumps(args, default=str)[:PREVIEW_CHARS]


def _ok(response: ToolMessage | Command[Any]) -> bool:
    return not (isinstance(response, ToolMessage) and response.status == "error")


def _summary(response: ToolMessage | Command[Any]) -> str:
    if not isinstance(response, ToolMessage):
        return "ok"
    if response.status == "error":
        return str(response.content)[:200]
    text = (
        response.content
        if isinstance(response.content, str)
        else json.dumps(response.content, default=str)
    )
    try:
        data = json.loads(text)
    except (TypeError, json.JSONDecodeError):
        return text[:200]
    if isinstance(data, dict):
        if "outcome" in data:
            return f"outcome={data['outcome']}"
        if "ok" in data:
            return f"ok={data['ok']}"
        if "operation_id" in data:
            return f"operation={data['operation_id']}"
    return text[:200]
