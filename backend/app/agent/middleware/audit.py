import json
import time
from collections.abc import Awaitable, Callable
from typing import Any

from langchain.agents.middleware import AgentMiddleware, ToolCallRequest
from langchain.agents.middleware.types import ModelRequest, ModelResponse
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langgraph.types import Command

from app.agent.events import emit
from app.agent.schemas.enums import Tier

PREVIEW_CHARS = 300


class AuditMiddleware(AgentMiddleware):
    """Emit tool_call, tool_result and llm_call events for the inner agent."""

    def __init__(self, *, node: str = "reproduction", tier: Tier = "large") -> None:
        super().__init__()
        self.node = node
        self.tier = tier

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
            node=self.node,
        )
        response = await handler(request)
        emit(
            "tool_result",
            {"tool": name, "ok": _ok(response), "summary": _summary(response)},
            node=self.node,
        )
        return response

    async def awrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], Awaitable[ModelResponse[Any]]],
    ) -> ModelResponse[Any]:
        started = time.perf_counter()
        response = await handler(request)
        message = _last_ai_message(response.result)
        if message is not None:
            usage = message.usage_metadata or {}
            emit(
                "llm_call",
                {
                    "tier": self.tier,
                    "model": message.response_metadata.get("model_name")
                    or _model_name(request.model),
                    "tokens_in": usage.get("input_tokens", 0),
                    "tokens_out": usage.get("output_tokens", 0),
                    "latency_ms": round((time.perf_counter() - started) * 1000),
                    "langsmith_run_url": None,
                },
                node=self.node,
            )
        return response


def _last_ai_message(messages: list[BaseMessage]) -> AIMessage | None:
    return next(
        (message for message in reversed(messages) if isinstance(message, AIMessage)),
        None,
    )


def _model_name(model: Any) -> str:
    return str(getattr(model, "model_name", "") or "")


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
