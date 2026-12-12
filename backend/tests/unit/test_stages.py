from unittest.mock import patch

from app.agent import stages
from app.agent.events import emit
from app.agent.graph import build_graph
from app.agent.stages import NODE_STAGE
from app.agent.state import VrState


def test_every_graph_node_has_a_stage() -> None:
    nodes = set(build_graph(None).nodes) - {"__start__"}
    assert nodes == set(NODE_STAGE)


async def test_events_inside_a_node_reach_the_graph_writer() -> None:
    seen: list[dict[str, object]] = []

    async def node(state: VrState) -> VrState:
        emit("llm_call", {"tier": "small"}, node="reproduction")
        return {}

    wrapped = stages.with_stage_events("reproduction", node)

    with patch.object(
        stages, "get_stream_writer", autospec=True, return_value=seen.append
    ):
        await wrapped({})

    assert [event["kind"] for event in seen] == [
        "stage_started",
        "llm_call",
        "stage_finished",
    ]
    assert seen[1]["node"] == "reproduction"
