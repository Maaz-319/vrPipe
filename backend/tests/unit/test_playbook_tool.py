from typing import TypedDict

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from app.agent.tools.playbook import (
    EMPTY_REFERENCE,
    find_playbook_sections,
    format_references,
    playbook_lookup,
    search_playbook,
)
from app.rag.chunkers import WholeDocChunker
from app.rag.retriever import FixedDataRetriever
from app.rag.runtime import STORE_CONFIG_KEY
from app.rag.types import PLAYBOOK, CollectionConfig, Hit

CONFIG = CollectionConfig(
    PLAYBOOK,
    None,
    WholeDocChunker(PLAYBOOK, "synthetic"),
    {"vuln_class", "section"},
    4,
    0.30,
    False,
)


def _hit(vuln_class: str, section: str, score: float) -> Hit:
    return Hit(
        chunk_id=f"playbook:{vuln_class}.md:{section}",
        payload=f"{vuln_class} {section}",
        metadata={"vuln_class": vuln_class, "section": section},
        score=score,
    )


def _retriever() -> FixedDataRetriever:
    hits = [
        _hit("bola", section, 0.4)
        for section in (
            "example_spec",
            "oracle_pattern",
            "description",
            "attack_pattern",
        )
    ]
    hits.append(_hit("sqli", "description", 0.9))
    return FixedDataRetriever({PLAYBOOK: CONFIG}, {PLAYBOOK: hits})


@pytest.mark.parametrize(
    ("vuln_class", "expected"),
    [("bola", "filter"), ("sqli", "filter"), ("other", "vector"), (None, "vector")],
)
def test_playbook_lookup(vuln_class, expected) -> None:
    assert playbook_lookup(vuln_class) == expected


async def test_known_class_returns_all_sections_in_order() -> None:
    hits = await find_playbook_sections(_retriever(), "read another user", "bola")
    assert [hit.metadata["section"] for hit in hits] == [
        "description",
        "attack_pattern",
        "oracle_pattern",
        "example_spec",
    ]
    assert {hit.metadata["vuln_class"] for hit in hits} == {"bola"}


async def test_class_without_sections_falls_back_to_vector_search() -> None:
    hits = await find_playbook_sections(_retriever(), "inject", "mass_assignment")
    assert hits[0].chunk_id == "playbook:sqli.md:description"
    assert len(hits) == 4


async def test_other_uses_vector_search() -> None:
    hits = await find_playbook_sections(_retriever(), "inject", "other")
    assert hits[0].score == 0.9
    assert len(hits) == 4


def test_format_references() -> None:
    assert format_references([]) == EMPTY_REFERENCE
    assert format_references([_hit("bola", "description", 1.0)]) == (
        '<reference source="playbook" id="playbook:bola.md:description">'
        "bola description</reference>"
    )


class _State(TypedDict, total=False):
    result: str


async def test_tool_emits_retrieval_event() -> None:
    async def call_tool(state: _State, config: RunnableConfig) -> _State:
        result = await search_playbook.ainvoke(
            {"query": "read another user", "vuln_class": "bola"}, config
        )
        return {"result": result}

    graph = StateGraph(_State)
    graph.add_node("call_tool", call_tool)
    graph.add_edge(START, "call_tool")
    graph.add_edge("call_tool", END)
    compiled = graph.compile()

    config: RunnableConfig = {"configurable": {STORE_CONFIG_KEY: _retriever()}}
    events = [
        chunk
        async for mode, chunk in compiled.astream(
            {}, config, stream_mode=["custom", "updates"]
        )
        if mode == "custom"
    ]
    assert events == [
        {
            "kind": "retrieval",
            "node": "reproduction",
            "payload": {
                "collection": PLAYBOOK,
                "chunk_ids": [
                    "playbook:bola.md:description",
                    "playbook:bola.md:attack_pattern",
                    "playbook:bola.md:oracle_pattern",
                    "playbook:bola.md:example_spec",
                ],
                "scores": [1.0, 1.0, 1.0, 1.0],
            },
        }
    ]
