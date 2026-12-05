from typing import Any

import pytest
from pydantic import BaseModel

from app.agent.schemas.llm import (
    ClaimCheckOut,
    CodeLocateNoRagOut,
    CodeLocateOut,
    CvssOut,
    DuplicateJudgementOut,
    ReportFactsOut,
    ScreeningOut,
    SummaryOut,
)

CLAIM = {
    "text": "Attacker read the victim email",
    "evidence_refs": ["attempt:1/vulnerable/run:1/step:4"],
}

SAMPLES: list[tuple[type[BaseModel], dict[str, Any]]] = [
    (
        ReportFactsOut,
        {
            "title": "Any user can read another user's email",
            "vuln_class": "bola",
            "endpoints": [{"method": "GET", "path": "/users/v1/{username}/email"}],
            "required_role": "authenticated_user",
            "preconditions": ["two registered users"],
            "steps": ["log in as attacker", "GET the victim's email"],
            "claimed_impact": "Read any user's email",
            "expected_secure_behavior": "403 for other users",
            "claimed_severity": "high",
            "claimed_cvss_vector": None,
            "version_referenced": None,
            "distinct_vulnerabilities": 1,
        },
    ),
    (
        ScreeningOut,
        {
            "decision": "out_of_scope",
            "out_of_scope_reason": "infra_or_config",
            "needs_info_reason": None,
            "reason": "The report is about TLS settings.",
        },
    ),
    (
        DuplicateJudgementOut,
        {
            "judgements": [
                {
                    "candidate_ref": "report:VR-0007",
                    "same_vulnerability": True,
                    "reason": "Same endpoint.",
                }
            ]
        },
    ),
    (
        ClaimCheckOut,
        {
            "targets_claimed_endpoint": True,
            "oracle_matches_claimed_impact": True,
            "setup_creates_needed_actors": True,
            "trivially_passing_risk": False,
            "reason": "The oracle reads the victim email as the attacker.",
        },
    ),
    (
        CvssOut,
        {
            "attack_vector": "N",
            "attack_vector_why": "Over HTTP",
            "attack_complexity": "L",
            "attack_complexity_why": "One request",
            "privileges_required": "L",
            "privileges_required_why": "Any user",
            "user_interaction": "N",
            "user_interaction_why": "None needed",
            "scope": "U",
            "scope_why": "Same app",
            "confidentiality": "L",
            "confidentiality_why": "Email leaked",
            "integrity": "N",
            "integrity_why": "Read only",
            "availability": "N",
            "availability_why": "No impact",
        },
    ),
    (
        CodeLocateOut,
        {
            "locations": [
                {"chunk_id": "code:12", "role": "handler", "why": "No owner check."}
            ]
        },
    ),
    (
        CodeLocateNoRagOut,
        {
            "locations": [
                {
                    "file": "api_views/users.py",
                    "function": "get_email",
                    "role": "handler",
                    "why": "No owner check.",
                }
            ]
        },
    ),
    (
        SummaryOut,
        {
            "headline": "Confirmed BOLA on the email endpoint",
            "what_was_reported": [CLAIM],
            "what_was_tested": [CLAIM],
            "how_it_was_reproduced": [CLAIM],
            "baseline_vs_candidate": [CLAIM],
            "duplicates_and_related": [],
            "severity": [CLAIM],
            "responsible_code": [CLAIM],
            "recommended_next_action": "Merge the PR",
        },
    ),
]


@pytest.mark.parametrize(
    ("model", "sample"), SAMPLES, ids=[m.__name__ for m, _ in SAMPLES]
)
def test_out_model_round_trips(model: type[BaseModel], sample: dict[str, Any]) -> None:
    assert model.model_validate(sample).model_dump() == sample


@pytest.mark.parametrize("model", [ReportFactsOut, CvssOut])
def test_tier_check_schemas_build(model: type[BaseModel]) -> None:
    assert model.model_json_schema()["properties"]
