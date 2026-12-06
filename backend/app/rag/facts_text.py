from collections.abc import Iterable

from app.agent.schemas.domain import EndpointMapping
from app.agent.schemas.llm import ReportFactsOut


def format_facts_text(
    facts: ReportFactsOut, mappings: Iterable[EndpointMapping]
) -> str:
    """Format screened facts, displaying the mapped operation ID or raw path alone when the HTTP method is absent."""

    operations: list[str] = []
    for mapping in mappings:
        operation = mapping.claimed_path
        if mapping.method_matches and mapping.operation_id is not None:
            operation = mapping.operation_id
        if mapping.claimed_method is not None:
            operation = f"{mapping.claimed_method} {operation}"
        operations.append(operation)

    return "\n".join(
        (
            f"class: {facts.vuln_class}",
            f"operations: {'; '.join(operations)}",
            f"role: {facts.required_role}",
            f"impact: {facts.claimed_impact}",
            f"secure behavior: {facts.expected_secure_behavior}",
        )
    )
