from app.agent.graph import build_graph
from app.agent.stages import NODE_STAGE


def test_every_graph_node_has_a_stage() -> None:
    nodes = set(build_graph(None).nodes) - {"__start__"}
    assert nodes == set(NODE_STAGE)
