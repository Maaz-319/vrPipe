from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agent import routing
from app.agent.nodes.dup_check import dup_check
from app.agent.nodes.intake import intake
from app.agent.nodes.integrate import integrate
from app.agent.nodes.reproduction import reproduction
from app.agent.nodes.review import human_review
from app.agent.nodes.routing import auto_close, close_approved, rejected, review_routing
from app.agent.nodes.screening import screening
from app.agent.nodes.summary import summary
from app.agent.nodes.triage import code_locate, cvss, triage_fanout
from app.agent.nodes.verdict import decide_verdict
from app.agent.state import VrState


def build_graph(checkpointer: BaseCheckpointSaver | None) -> CompiledStateGraph:
    """Compile the report graph (technical_plan §2). Thread ID = report ID."""
    graph = StateGraph(VrState)
    graph.add_node("intake", intake)
    graph.add_node("screening", screening)
    graph.add_node("dup_check", dup_check)
    graph.add_node("reproduction", reproduction)
    graph.add_node("triage_fanout", triage_fanout)
    graph.add_node("cvss", cvss)
    graph.add_node("code_locate", code_locate)
    graph.add_node("decide_verdict", decide_verdict)
    graph.add_node("summary", summary)
    graph.add_node("review_routing", review_routing)
    graph.add_node("human_review", human_review)
    graph.add_node("integrate", integrate)
    graph.add_node("close_approved", close_approved)
    graph.add_node("rejected", rejected)
    graph.add_node("auto_close", auto_close)

    graph.add_edge(START, "intake")
    graph.add_edge("intake", "screening")
    graph.add_conditional_edges("screening", routing.route_after_screening)
    graph.add_conditional_edges("dup_check", routing.route_after_dup_check)
    graph.add_conditional_edges("reproduction", routing.route_after_reproduction)
    graph.add_edge("triage_fanout", "cvss")
    graph.add_edge("triage_fanout", "code_locate")
    graph.add_edge(["cvss", "code_locate"], "decide_verdict")
    graph.add_edge("decide_verdict", "summary")
    graph.add_edge("summary", "review_routing")
    graph.add_conditional_edges("review_routing", routing.route_after_review_routing)
    graph.add_conditional_edges("human_review", routing.route_after_human_review)
    for closer in ("integrate", "close_approved", "rejected", "auto_close"):
        graph.add_edge(closer, END)
    return graph.compile(checkpointer=checkpointer)
