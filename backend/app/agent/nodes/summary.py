import json
import re

from app.agent.events import emit_llm_call
from app.agent.llm import structured
from app.agent.middleware.injection_guard import wrap_untrusted_report
from app.agent.prompt_loader import load_prompt
from app.agent.schemas.domain import (
    Claim,
    EvidenceItem,
    ReportFacts,
    SpecAttempt,
    Summary,
)
from app.agent.schemas.enums import EvidenceKind
from app.agent.schemas.llm import ClaimOut, SummaryOut
from app.agent.schemas.runner import CalibrateResult, RunTarget
from app.agent.state import VrState

FACT_FIELDS = tuple(
    name for name in ReportFacts.model_fields if name not in {"model", "facts_text"}
)
TARGET_NAMES: dict[RunTarget, str] = {"vulnerable": "baseline", "secure": "candidate"}
UNSAFE_ANCHOR_CHARS = re.compile(r"[^A-Za-z0-9_-]")


class MissingSummaryInput(KeyError):
    """The summary node ran before the state it explains was written."""


async def summary(state: VrState) -> VrState:
    """Write the maintainer summary and the evidence index for this report (technical_plan §6.9)."""
    if state.get("facts") is None:
        raise MissingSummaryInput("facts")
    if state.get("screening") is None:
        raise MissingSummaryInput("screening")
    if state.get("verdict") is None:
        raise MissingSummaryInput("verdict")
    index = build_evidence_index(state)
    result = await structured(
        "small",
        SummaryOut,
        system=load_prompt("summary"),
        user=build_summary_message(state, index),
        node="summary",
    )
    emit_llm_call("summary", "small", result)
    return {
        "summary": check_claims(result.value, index, model=result.model),
        "evidence_index": index,
    }


def build_evidence_index(state: VrState) -> dict[str, EvidenceItem]:
    """List every evidence ref that exists for this report, following the §7 grammar."""
    index: dict[str, EvidenceItem] = {}
    _add_facts(index, state.get("facts"))
    _add_single(index, "screening", "screening", state.get("screening"))
    for attempt in state.get("attempts", []):
        _add_attempt(index, attempt)
    for duplicate in state.get("duplicates", []):
        _add_ref(index, f"dup:{duplicate.report_id}", "dup", "Duplicate report")
    for related in state.get("related", []):
        _add_ref(index, f"related:{related.report_id}", "related", "Related report")
    for covered in state.get("covered_by", []):
        _add_ref(index, f"covered:{covered.spec_id}", "covered", "Covered by spec")
    cvss = state.get("cvss")
    if cvss is not None:
        for metric in cvss.metrics:
            _add_ref(index, f"cvss:{metric.metric}", "cvss", f"CVSS {metric.metric}")
    for location in state.get("code_locations", []):
        _add_ref(
            index,
            f"code:{location.file}#{location.function}",
            "code",
            f"{location.file}#{location.function}",
        )
    verdict = state.get("verdict")
    if verdict is not None:
        _add_ref(index, "verdict", "verdict", f"Verdict: {verdict.value}")
    return index


def check_claims(
    out: SummaryOut, index: dict[str, EvidenceItem], *, model: str
) -> Summary:
    """Drop cited refs that are not in the index, and mark a claim unsupported when none are left."""

    def checked(claims: list[ClaimOut]) -> list[Claim]:
        result = []
        for claim in claims:
            refs = [ref for ref in claim.evidence_refs if ref in index]
            result.append(
                Claim(text=claim.text, evidence_refs=refs, unsupported=not refs)
            )
        return result

    return Summary(
        headline=out.headline,
        what_was_reported=checked(out.what_was_reported),
        what_was_tested=checked(out.what_was_tested),
        how_it_was_reproduced=checked(out.how_it_was_reproduced),
        baseline_vs_candidate=checked(out.baseline_vs_candidate),
        duplicates_and_related=checked(out.duplicates_and_related),
        severity=checked(out.severity),
        responsible_code=checked(out.responsible_code),
        recommended_next_action=out.recommended_next_action,
        model=model,
    )


def build_summary_message(state: VrState, index: dict[str, EvidenceItem]) -> str:
    """Trusted context, the raw report as untrusted data, and the only refs the model may cite."""
    parts = [f"<report_facts>{_facts_json(state)}</report_facts>"]
    report_md = state.get("report_md")
    if report_md:
        parts.append(wrap_untrusted_report(report_md))
    screening = state.get("screening")
    if screening is not None:
        parts.append(f"<screening>{screening.model_dump_json()}</screening>")
    attempts = state.get("attempts", [])
    if attempts:
        parts.append(
            "<untrusted_response>"
            f"<attempts>{json.dumps(_attempts_payload(attempts))}</attempts>"
            "</untrusted_response>"
        )
    cvss = state.get("cvss")
    if cvss is not None:
        parts.append(f"<cvss>{cvss.model_dump_json()}</cvss>")
    locations = state.get("code_locations", [])
    if locations:
        parts.append(
            f"<code_locations>{json.dumps([item.model_dump() for item in locations])}</code_locations>"
        )
    for tag, items in (
        ("duplicates", state.get("duplicates", [])),
        ("related", state.get("related", [])),
        ("covered_by", state.get("covered_by", [])),
    ):
        if items:
            parts.append(
                "<untrusted_history>"
                f"<{tag}>{json.dumps([item.model_dump() for item in items])}</{tag}>"
                "</untrusted_history>"
            )
    verdict = state.get("verdict")
    if verdict is not None:
        parts.append(f"<verdict>{verdict.model_dump_json()}</verdict>")
    allowed = [
        {"ref": item.ref, "kind": item.kind, "label": item.label}
        for item in index.values()
    ]
    parts.append(f"<evidence>{json.dumps(allowed)}</evidence>")
    return "\n".join(parts)


def _facts_json(state: VrState) -> str:
    facts = state.get("facts")
    if facts is None:
        return "{}"
    return json.dumps(facts.model_dump(include=set(FACT_FIELDS)))


def _attempts_payload(attempts: list[SpecAttempt]) -> list[dict]:
    return [
        {
            "attempt_no": attempt.attempt_no,
            "outcome": attempt.outcome,
            "error": attempt.error,
            "spec": attempt.yaml,
            "claim_check": (
                attempt.claim_check.model_dump()
                if attempt.claim_check is not None
                else None
            ),
            "runs": _runs_payload(attempt.calibrate),
            "exchanges": _exchanges_payload(attempt.calibrate),
        }
        for attempt in attempts
    ]


def _runs_payload(calibrate: CalibrateResult | None) -> list[dict]:
    if calibrate is None:
        return []
    return [
        {
            "target": TARGET_NAMES[run.target],
            "run_no": run.run_no,
            "status": run.status,
            "failed_step": run.failed_step,
            "failed_step_is_oracle": run.failed_step_is_oracle,
            "steps": [
                {
                    "index": step.index,
                    "name": step.name,
                    "is_oracle": step.is_oracle,
                    "status": step.status,
                    "failed_assertions": step.failed_assertions,
                }
                for step in run.steps
            ],
        }
        for run in calibrate.runs
    ]


def _exchanges_payload(calibrate: CalibrateResult | None) -> list[dict]:
    if calibrate is None:
        return []
    return [
        {
            "seq": exchange.seq,
            "target": TARGET_NAMES[exchange.target],
            "method": exchange.method,
            "path": exchange.path,
            "status": exchange.status,
        }
        for exchange in calibrate.exchanges
    ]


def _add_facts(index: dict[str, EvidenceItem], facts: ReportFacts | None) -> None:
    if facts is None:
        return
    for name in FACT_FIELDS:
        value = getattr(facts, name)
        if value in (None, "", []):
            continue
        _add_ref(index, f"facts:{name}", "facts", f"Report fact: {name}")


def _add_attempt(index: dict[str, EvidenceItem], attempt: SpecAttempt) -> None:
    number = attempt.attempt_no
    _add_ref(index, f"attempt:{number}", "attempt", f"Attempt {number}")
    _add_ref(index, f"attempt:{number}/spec", "spec", f"Attempt {number} spec")
    if attempt.claim_check is not None:
        _add_ref(
            index,
            f"claim_check:{number}",
            "claim_check",
            f"Claim check {number}",
        )
    calibrate = attempt.calibrate
    if calibrate is None:
        return
    for run in calibrate.runs:
        target = TARGET_NAMES[run.target]
        for step in run.steps:
            _add_ref(
                index,
                f"attempt:{number}/{target}/run:{run.run_no}/step:{step.index}",
                "step",
                f"Attempt {number} {target} run {run.run_no} step {step.index}: {step.name}",
            )
    for exchange in calibrate.exchanges:
        _add_ref(
            index,
            f"attempt:{number}/exchange:{exchange.seq}",
            "exchange",
            f"Attempt {number} exchange {exchange.seq}: {exchange.method} {exchange.path}",
        )


def _add_single(
    index: dict[str, EvidenceItem], ref: str, kind: EvidenceKind, value: object | None
) -> None:
    if value is not None:
        _add_ref(index, ref, kind, ref.capitalize())


def _add_ref(
    index: dict[str, EvidenceItem], ref: str, kind: EvidenceKind, label: str
) -> None:
    index[ref] = EvidenceItem(ref=ref, kind=kind, label=label, ui_anchor=_anchor(ref))


def _anchor(ref: str) -> str:
    return UNSAFE_ANCHOR_CHARS.sub("-", ref)
