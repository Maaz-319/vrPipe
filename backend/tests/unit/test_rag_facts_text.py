from app.agent.schemas.domain import EndpointMapping, ReportFacts
from app.rag.facts_text import format_facts_text


def test_facts_text_formats_mapped_operations_and_unmapped_paths() -> None:
    facts = ReportFacts(
        model="synthetic-model",
        title="Synthetic access policy report",
        vuln_class="bola",
        endpoints=[],
        required_role="authenticated_user",
        preconditions=["Sample fixture"],
        steps=["Fixture review notes"],
        claimed_impact="Order details may be disclosed",
        expected_secure_behavior="Return a generic denial",
        claimed_severity=None,
        claimed_cvss_vector=None,
        version_referenced=None,
        distinct_vulnerabilities=1,
    )
    mappings = [
        EndpointMapping(
            claimed_method="GET",
            claimed_path="/orders",
            operation_id="listOrders",
            method_matches=True,
        ),
        EndpointMapping(
            claimed_method="POST",
            claimed_path="/unmapped",
            operation_id=None,
            method_matches=False,
        ),
        EndpointMapping(
            claimed_method="DELETE",
            claimed_path="/orders",
            operation_id="listOrders",
            method_matches=False,
        ),
        EndpointMapping(
            claimed_method=None,
            claimed_path="/inventory",
            operation_id="listInventory",
            method_matches=True,
        ),
        EndpointMapping(
            claimed_method=None,
            claimed_path="/unknown",
            operation_id=None,
            method_matches=False,
        ),
    ]

    assert format_facts_text(facts, mappings) == (
        "class: bola\n"
        "operations: GET listOrders; POST /unmapped; DELETE /orders; listInventory; /unknown\n"
        "role: authenticated_user\n"
        "impact: Order details may be disclosed\n"
        "secure behavior: Return a generic denial"
    )
