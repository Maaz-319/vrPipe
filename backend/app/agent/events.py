from typing import Any

from langgraph.config import get_stream_writer


def emit(kind: str, payload: dict[str, Any], *, node: str) -> None:
    """Write one event to the graph's custom stream.

    The job runner turns these into `audit_events` rows and live SSE messages.
    """
    get_stream_writer()({"kind": kind, "node": node, "payload": payload})
