from datetime import UTC, datetime

import pytest
import yaml

from app.agent.routing import MissingStateError
from app.agent.saved_specs import approved_spec, with_spec_id
from app.agent.schemas.domain import (
    AttemptPrechecks,
    HumanDecision,
    ReproOutcome,
    Screening,
    SpecAttempt,
    VerdictResult,
)
from app.agent.schemas.enums import Verdict
from app.agent.schemas.runner import Prechecks, ValidateResult
from app.agent.state import VrState
from app.rag.runtime import SPEC_YAML_KEY
from tests.unit.test_rag_history import FACTS, MAPPINGS

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def _attempt(attempt_no: int) -> SpecAttempt:
    return SpecAttempt(
        attempt_no=attempt_no,
        yaml=f"version: 1\nid: VR-0042-A{attempt_no}\nname: read another user\n",
        prechecks=AttemptPrechecks(
            validation=ValidateResult(
                ok=True,
                errors=[],
                prechecks=Prechecks(
                    has_oracle=True,
                    oracle_last=True,
                    size_ok=True,
                    placeholders_ok=True,
                ),
            ),
            oracle_matches_operation=True,
            passed=True,
        ),
        claim_check=None,
        calibrate=None,
        outcome="red_fix_verified",
        error=None,
        created_at=NOW,
    )


def _state(verdict: Verdict) -> VrState:
    return {
        "report_id": "VR-0042",
        "facts": FACTS.model_copy(update={"facts_text": "class: bola"}),
        "screening": Screening(
            decision="testable",
            out_of_scope_reason=None,
            needs_info_reason=None,
            reason="because",
            mappings=MAPPINGS,
            decided_by="rule",
        ),
        "attempts": [_attempt(1), _attempt(2), _attempt(3)],
        "repro": ReproOutcome(
            outcome="red",
            final_attempt_no=2,
            fixed_in_candidate=True,
            attempts_used=3,
            last_error=None,
        ),
        "verdict": VerdictResult(
            value=verdict,
            confidence="high",
            rule_id="R1",
            reason="because",
            evidence_refs=[],
        ),
        "decision": HumanDecision(action="approve", reason=None, decided_at=NOW),
    }


def test_confirmed_report_saves_its_final_attempt_under_the_report_id() -> None:
    spec = approved_spec(_state("confirmed_fix_verified"))

    assert spec is not None
    stored = yaml.safe_load(spec.row.yaml)
    assert stored["id"] == "VR-0042"
    assert stored["name"] == "read another user"
    assert list(stored) == ["version", "id", "name"]
    assert spec.row.id == spec.row.report_id == "VR-0042"
    assert spec.row.operation_ids == ["getItem"]
    assert spec.row.methods == ["GET", "DELETE"]
    assert spec.row.approved_at == NOW
    assert spec.doc.source_id == "VR-0042"
    assert spec.doc.text == "class: bola\nspec: read another user"
    assert spec.doc.metadata[SPEC_YAML_KEY] == spec.row.yaml
    assert spec.doc.metadata["vuln_class"] == "bola"


def test_other_verdicts_save_nothing() -> None:
    assert approved_spec(_state("not_reproduced")) is None


def test_missing_final_attempt_is_an_error() -> None:
    state = _state("confirmed_not_fixed")
    state["attempts"] = [_attempt(1)]

    with pytest.raises(MissingStateError):
        approved_spec(state)


def test_spec_without_a_name_is_rejected() -> None:
    with pytest.raises(TypeError):
        with_spec_id("- just a list", "VR-0042")
