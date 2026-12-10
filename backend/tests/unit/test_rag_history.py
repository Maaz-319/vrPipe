import pytest

from app.agent.nodes.dup_check import MissingDupCheckInput, run_dup_check
from app.agent.schemas.domain import EndpointMapping, ReportFacts, Screening
from app.agent.state import VrState
from app.rag.history import history_doc
from app.rag.types import HISTORY
from tests.conftest import RecordingStore, synthetic_collections

HISTORY_CONFIG = synthetic_collections()[HISTORY]

FACTS = ReportFacts(
    model="synthetic-model",
    title="Synthetic access report",
    vuln_class="bola",
    endpoints=[],
    required_role="authenticated_user",
    preconditions=[],
    steps=[],
    claimed_impact="Another user's record is shown",
    expected_secure_behavior="Return a denial",
    claimed_severity=None,
    claimed_cvss_vector=None,
    version_referenced=None,
    distinct_vulnerabilities=1,
)

MAPPINGS = [
    EndpointMapping(
        claimed_method="GET",
        claimed_path="/items/{id}",
        operation_id="getItem",
        method_matches=True,
    ),
    EndpointMapping(
        claimed_method="GET",
        claimed_path="/items/{id}/",
        operation_id="getItem",
        method_matches=True,
    ),
    EndpointMapping(
        claimed_method="DELETE",
        claimed_path="/items",
        operation_id="listItems",
        method_matches=False,
    ),
    EndpointMapping(
        claimed_method=None,
        claimed_path="/unknown",
        operation_id=None,
        method_matches=False,
    ),
]


def test_history_doc_metadata_keeps_only_mapped_operations() -> None:
    doc = history_doc("VR-0042", "app", "facts text", FACTS, MAPPINGS)
    assert doc.source_id == "VR-0042"
    assert doc.text == "facts text"
    assert doc.metadata == {
        "report_id": "VR-0042",
        "source": "app",
        "vuln_class": "bola",
        "operation_ids": ["getItem"],
        "methods": ["GET", "DELETE"],
        "verdict": None,
        "status": "processing",
    }


async def test_dup_check_upserts_history_and_fills_facts_text(
    rag_store: RecordingStore,
) -> None:
    screening = Screening(
        decision="testable",
        out_of_scope_reason=None,
        needs_info_reason=None,
        reason="Clear report",
        mappings=MAPPINGS,
        decided_by="rule",
    )
    state: VrState = {
        "report_id": "VR-0042",
        "source": "eval",
        "facts": FACTS,
        "screening": screening,
    }
    update = await run_dup_check(state, rag_store, HISTORY_CONFIG)

    assert update.get("duplicates") == []
    assert update.get("related") == []
    assert update.get("covered_by") == []
    facts = update.get("facts")
    assert facts is not None
    facts_text = facts.facts_text
    assert facts_text is not None
    assert facts_text.startswith("class: bola\n")

    [(collection, chunks, prune)] = rag_store.calls
    assert collection == HISTORY
    assert prune is False
    [chunk] = chunks
    assert chunk.chunk_id == "history:VR-0042:document"
    assert chunk.text == facts_text
    assert chunk.metadata["source"] == "eval"
    assert chunk.metadata["operation_ids"] == ["getItem"]


async def test_dup_check_requires_screening(rag_store: RecordingStore) -> None:
    state: VrState = {"report_id": "VR-0042", "source": "app", "facts": FACTS}
    with pytest.raises(MissingDupCheckInput):
        await run_dup_check(state, rag_store, HISTORY_CONFIG)
