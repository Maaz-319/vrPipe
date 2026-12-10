from typing import Literal

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from app.agent.events import emit
from app.agent.schemas.enums import VulnClass
from app.rag.chunkers import PLAYBOOK_SECTIONS
from app.rag.retriever import Retriever
from app.rag.runtime import store_from
from app.rag.types import PLAYBOOK, Hit

PLAYBOOK_K = 4
SECTION_ORDER = {
    section: index for index, section in enumerate(PLAYBOOK_SECTIONS.values())
}
EMPTY_REFERENCE = (
    '<reference source="playbook">No playbook entries are indexed yet.</reference>'
)


def playbook_lookup(vuln_class: VulnClass | None) -> Literal["filter", "vector"]:
    """A known class reads its sections by exact filter. `other` or no class searches by vector."""
    if vuln_class is None or vuln_class == "other":
        return "vector"
    return "filter"


async def find_playbook_sections(
    retriever: Retriever, query: str, vuln_class: VulnClass | None
) -> list[Hit]:
    """Playbook recipe (technical_plan §3.4). A class with no sections falls back to vector search."""
    if vuln_class is not None and playbook_lookup(vuln_class) == "filter":
        hits = await retriever.get_by_filter(PLAYBOOK, {"vuln_class": vuln_class})
        if hits:
            return sorted(hits, key=lambda hit: SECTION_ORDER[hit.metadata["section"]])
    return await retriever.search(PLAYBOOK, query, k=PLAYBOOK_K)


def format_references(hits: list[Hit]) -> str:
    """Trusted playbook sections in `<reference>` tags (technical_plan §3.5)."""
    if not hits:
        return EMPTY_REFERENCE
    return "\n".join(
        f'<reference source="playbook" id="{hit.chunk_id}">{hit.payload}</reference>'
        for hit in hits
    )


@tool
async def search_playbook(
    query: str, config: RunnableConfig, vuln_class: VulnClass | None = None
) -> str:
    """Search the playbook for attack and oracle patterns for a vulnerability class.

    Pass the report's `vuln_class` to get all sections for that class. Without a
    class, or for `other`, the query is matched against every playbook section.
    """
    hits = await find_playbook_sections(store_from(config), query, vuln_class)
    emit(
        "retrieval",
        {
            "collection": PLAYBOOK,
            "chunk_ids": [hit.chunk_id for hit in hits],
            "scores": [hit.score for hit in hits],
        },
        node="reproduction",
    )
    return format_references(hits)
