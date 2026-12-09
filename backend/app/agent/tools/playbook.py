from langchain_core.tools import tool

from app.agent.events import emit
from app.agent.schemas.enums import VulnClass


@tool
async def search_playbook(query: str, vuln_class: VulnClass | None = None) -> str:
    """Search the playbook for attack and oracle patterns for a vulnerability class.

    The real retrieval backend lands in #47. Until then this returns an empty
    reference block so the reproduction agent still runs end to end.
    """
    emit(
        "retrieval",
        {"collection": "playbook", "chunk_ids": [], "scores": []},
        node="reproduction",
    )
    return (
        '<reference source="playbook">No playbook entries are indexed yet.</reference>'
    )
