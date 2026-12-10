from typing import Any

from langgraph.config import get_stream_writer
from pydantic import BaseModel

from app.agent.llm import StructuredResult
from app.agent.schemas.enums import Tier


def emit(kind: str, payload: dict[str, Any], *, node: str) -> None:
    """Write one event to the graph's custom stream.

    The job runner turns these into `audit_events` rows and live SSE messages.
    """
    get_stream_writer()({"kind": kind, "node": node, "payload": payload})


def emit_llm_call(node: str, tier: Tier, result: StructuredResult[BaseModel]) -> None:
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
