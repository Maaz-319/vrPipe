import json

from app.agent.events import emit_llm_call
from app.agent.llm import structured
from app.agent.nodes.reproduction import vampi_operations
from app.agent.openapi_index import ClaimMatch, OpenApiOperation, map_claim
from app.agent.prompt_loader import load_prompt
from app.agent.schemas.domain import EndpointMapping, ReportFacts, Screening
from app.agent.schemas.llm import ScreeningOut
from app.agent.state import VrState


class MissingScreeningInput(KeyError):
    """The screening node ran before intake wrote the facts."""


async def screening(state: VrState) -> VrState:
    """Decide whether the report is testable: code rules first, then the small tier (technical_plan §6.2)."""
    facts = state.get("facts")
    if facts is None:
        raise MissingScreeningInput("facts")
    return {"screening": await run_screening(facts, vampi_operations())}


async def run_screening(
    facts: ReportFacts, operations: list[OpenApiOperation]
) -> Screening:
    matches = [
        map_claim(claim.method, claim.path, operations) for claim in facts.endpoints
    ]
    by_rule = screen_by_rules(facts, matches)
    if by_rule is not None:
        return by_rule
    mappings = [match.mapping for match in matches]
    result = await structured(
        "small",
        ScreeningOut,
        system=load_prompt("screening"),
        user=build_screening_message(facts, mappings, operations),
        node="screening",
    )
    emit_llm_call("screening", "small", result)
    return from_llm(result.value, mappings)


def screen_by_rules(facts: ReportFacts, matches: list[ClaimMatch]) -> Screening | None:
    """Apply the deterministic §6.2 rules in order. None means no rule fired."""
    mappings = [match.mapping for match in matches]
    if facts.distinct_vulnerabilities > 1:
        return Screening(
            decision="out_of_scope",
            out_of_scope_reason="multiple_vulnerabilities",
            needs_info_reason=None,
            reason="The report describes more than one vulnerability. Submit each one separately.",
            mappings=mappings,
            decided_by="rule",
        )
    if not facts.endpoints:
        return Screening(
            decision="needs_info",
            out_of_scope_reason=None,
            needs_info_reason="no_endpoint",
            reason="The report names no endpoint to test.",
            mappings=mappings,
            decided_by="rule",
        )
    if not any(match.mapped for match in matches):
        return Screening(
            decision="invalid_endpoint",
            out_of_scope_reason=None,
            needs_info_reason=None,
            reason="None of the claimed endpoints exist in VAmPI with the claimed method.",
            mappings=mappings,
            decided_by="rule",
        )
    return None


def from_llm(answer: ScreeningOut, mappings: list[EndpointMapping]) -> Screening:
    """Wrap the model's answer, dropping any reason that does not belong to its decision."""
    return Screening(
        decision=answer.decision,
        out_of_scope_reason=answer.out_of_scope_reason
        if answer.decision == "out_of_scope"
        else None,
        needs_info_reason=answer.needs_info_reason
        if answer.decision == "needs_info"
        else None,
        reason=answer.reason,
        mappings=mappings,
        decided_by="llm",
    )


def build_screening_message(
    facts: ReportFacts,
    mappings: list[EndpointMapping],
    operations: list[OpenApiOperation],
) -> str:
    listed = [
        {"operation_id": op.operation_id, "method": op.method, "path": op.path}
        for op in operations
    ]
    return (
        f"<operations>{json.dumps(listed)}</operations>\n"
        f"<endpoint_mappings>{json.dumps([m.model_dump() for m in mappings])}</endpoint_mappings>\n"
        f"<report_facts>{facts.model_dump_json()}</report_facts>"
    )
