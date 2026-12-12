import time
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any

from langgraph.config import get_stream_writer

from app.agent.events import bind_writer, emit, unbind_writer
from app.agent.schemas.enums import Stage, Status
from app.agent.state import VrState

NodeFn = Callable[..., Awaitable[VrState]]

NODE_STAGE: dict[str, Stage] = {
    "intake": "intake",
    "screening": "screening",
    "dup_check": "dup_check",
    "reproduction": "reproduction",
    "triage_fanout": "triage",
    "cvss": "triage",
    "code_locate": "triage",
    "decide_verdict": "verdict",
    "summary": "summary",
    "review_routing": "routing",
    "human_review": "review",
    "integrate": "integrate",
    "close_approved": "done",
    "rejected": "done",
    "auto_close": "done",
}


def emit_event(kind: str, node: str, payload: dict[str, Any]) -> None:
    """Send one custom graph event. The job runner saves it to the audit trail and streams it (technical_plan §10.3)."""
    emit(kind, payload, node=node)


def emit_status(node: str, to: Status) -> None:
    """Ask the job runner to move the report to `to`. It fills `from` and emits `status_changed`."""
    emit_event("status_changed", node, {"to": to})


def with_stage_events(name: str, fn: NodeFn) -> NodeFn:
    """Wrap a node so it emits stage_started and stage_finished (with duration_ms) for its `NODE_STAGE` stage."""
    stage = NODE_STAGE[name]

    @wraps(fn)
    async def wrapped(*args: Any, **kwargs: Any) -> VrState:
        token = bind_writer(get_stream_writer())
        try:
            emit_event("stage_started", name, {"stage": stage})
            started = time.monotonic()
            result = await fn(*args, **kwargs)
            duration_ms = int((time.monotonic() - started) * 1000)
            emit_event(
                "stage_finished", name, {"stage": stage, "duration_ms": duration_ms}
            )
            return result
        finally:
            unbind_writer(token)

    return wrapped
