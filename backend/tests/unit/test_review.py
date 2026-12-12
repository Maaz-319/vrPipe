import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from app.agent.nodes.review import human_review
from app.agent.nodes.verdict import MissingReportId
from app.agent.state import VrState


async def test_human_review_interrupts_then_records_the_decision() -> None:
    graph = StateGraph(VrState)
    graph.add_node("human_review", human_review)
    graph.add_edge(START, "human_review")
    graph.add_edge("human_review", END)
    compiled = graph.compile(checkpointer=InMemorySaver())
    config: RunnableConfig = {"configurable": {"thread_id": "VR-0005"}}

    await compiled.ainvoke({"report_id": "VR-0005"}, config)
    paused = await compiled.aget_state(config)

    assert [i.value for i in paused.interrupts] == [{"report_id": "VR-0005"}]
    assert "decision" not in paused.values

    resume = {"action": "reject", "reason": "dup", "decided_at": "2026-12-10T12:00:00Z"}
    events = [
        chunk
        async for chunk in compiled.astream(
            Command(resume=resume), config, stream_mode="custom"
        )
    ]
    done = await compiled.aget_state(config)

    assert events == [
        {
            "kind": "human_action",
            "node": "human_review",
            "payload": {"action": "reject", "reason": "dup"},
        }
    ]

    decision = done.values["decision"]
    assert decision.action == "reject"
    assert decision.reason == "dup"
    assert not done.interrupts


async def test_human_review_needs_report_id() -> None:
    with pytest.raises(MissingReportId):
        await human_review({})
