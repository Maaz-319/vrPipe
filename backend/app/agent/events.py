from collections.abc import Callable
from contextvars import ContextVar, Token
from typing import TYPE_CHECKING, Any

from langgraph.config import get_stream_writer
from pydantic import BaseModel

from app.agent.schemas.enums import Tier

if TYPE_CHECKING:
    from app.agent.llm import StructuredOutputError, StructuredResult

Writer = Callable[[dict[str, Any]], None]
_writer: ContextVar[Writer | None] = ContextVar("vrpipe_event_writer", default=None)


def bind_writer(writer: Writer) -> Token[Writer | None]:
    """Send events from this node, and from agents it runs, to the graph's custom stream.

    A nested agent gets its own stream writer, so middleware inside it would otherwise
    write to a stream nobody reads. Pass the returned token to `unbind_writer`.
    """
    return _writer.set(writer)


def unbind_writer(token: Token[Writer | None]) -> None:
    """Restore the writer that was bound before `bind_writer`."""
    _writer.reset(token)


def stream_writer() -> Writer:
    """The writer bound to the running node, or the graph's own writer outside a bound node."""
    writer = _writer.get()
    return writer if writer is not None else get_stream_writer()


def emit(kind: str, payload: dict[str, Any], *, node: str) -> None:
    """Write one event to the graph's custom stream.

    The job runner turns these into `audit_events` rows and live SSE messages.
    """
    stream_writer()({"kind": kind, "node": node, "payload": payload})


def emit_llm_call(node: str, tier: Tier, result: "StructuredResult[BaseModel]") -> None:
    """Emit the `llm_call` event for one `structured()` call."""
    emit(
        "llm_call",
        {
            "tier": tier,
            "model": result.model,
            "tokens_in": result.tokens_in,
            "tokens_out": result.tokens_out,
            "latency_ms": result.latency_ms,
            "langsmith_run_url": None,
        },
        node=node,
    )


def emit_failed_llm_call(error: "StructuredOutputError") -> None:
    """Emit `llm_call` for a `structured()` call that never parsed, so its tokens count.

    Does nothing outside a graph run (the eval baseline), where no event stream exists.
    """
    writer = _writer.get()
    if writer is None:
        try:
            writer = get_stream_writer()
        except RuntimeError:
            return
    writer(
        {
            "kind": "llm_call",
            "node": error.node,
            "payload": {
                "tier": error.tier,
                "model": error.model,
                "tokens_in": error.tokens_in,
                "tokens_out": error.tokens_out,
                "latency_ms": error.latency_ms,
                "langsmith_run_url": None,
            },
        }
    )
