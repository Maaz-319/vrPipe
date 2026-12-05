from datetime import UTC, datetime, timedelta
from typing import Any

from app.agent.schemas.domain import (
    Claim,
    CvssMetric,
    EndpointMapping,
)
from app.agent.schemas.llm import EndpointClaimOut
from app.agent.schemas.runner import Prechecks, StepResult, TargetRun
from app.schemas.events import (
    AttemptRecordedEvent,
    AttemptRecordedPayload,
    LlmCallEvent,
    LlmCallPayload,
    ReportEvent,
    RoutingEvent,
    StageFinishedEvent,
    StagePayload,
    StageStartedEvent,
    StatusChangedEvent,
    StatusChangedPayload,
    ToolCallEvent,
    ToolCallPayload,
    ToolResultEvent,
    ToolResultPayload,
    VerdictEvent,
    VerdictPayload,
)
from app.schemas.reports import (
    AttemptDetailResponse,
    AttemptSummaryDto,
    CalibrateDto,
    ClaimCheckDto,
    CodeLocationDto,
    CvssDto,
    ErrorDto,
    EvidenceItemDto,
    ExchangeDto,
    PrStatusResponse,
    RelatedDto,
    ReportDetailResponse,
    ReportFactsDto,
    ReportListItem,
    ReportStatsResponse,
    ReproDto,
    RoutingDto,
    ScreeningDto,
    SummaryDto,
    ValidateDto,
    VerdictDto,
)
from app.schemas.settings import SettingsResponse

BASE_TIME = datetime(2026, 12, 5, 9, 0, tzinfo=UTC)

SPEC_YAML = """version: 1
id: VR-0002-A2
target:
  base_url: http://127.0.0.1:5000
steps:
  - name: "setup: register victim"
    request:
      method: POST
      path: /users/v1/register
      json: {username: "victim-${RUN_ID}", password: "pass-1", email: "victim-${RUN_ID}@example.test"}
  - name: "oracle: attacker cannot change victim email"
    request:
      method: PUT
      path: /users/v1/victim-${RUN_ID}/email
      json: {email: "attacker-${RUN_ID}@example.test"}
    expect:
      status: 401
"""

REPORT_MD = """# Any user can change another user's email

A logged-in user can call PUT /users/v1/{username}/email with another
username and the email of that account changes.
"""


def _at(minutes: int) -> datetime:
    return BASE_TIME + timedelta(minutes=minutes)


def _validation_ok() -> ValidateDto:
    return ValidateDto(
        ok=True,
        errors=[],
        prechecks=Prechecks(
            has_oracle=True, oracle_last=True, size_ok=True, placeholders_ok=True
        ),
    )


def _claim_check() -> ClaimCheckDto:
    return ClaimCheckDto(
        targets_claimed_endpoint=True,
        oracle_matches_claimed_impact=True,
        setup_creates_needed_actors=True,
        trivially_passing_risk=False,
        reason="The oracle calls the claimed email endpoint as another user.",
        passed=True,
        model="fixture-large",
    )


def _exchanges() -> list[ExchangeDto]:
    return [
        ExchangeDto(
            seq=1,
            target="vulnerable",
            method="PUT",
            path="/users/v1/victim-1/email",
            status=204,
            request_headers={"Content-Type": "application/json"},
            request_body='{"email": "attacker-1@example.test"}',
            response_body=None,
            ms=12,
        ),
        ExchangeDto(
            seq=2,
            target="secure",
            method="PUT",
            path="/users/v1/victim-1/email",
            status=401,
            request_headers={"Content-Type": "application/json"},
            request_body='{"email": "attacker-1@example.test"}',
            response_body='{"status": "fail", "message": "Unauthorized"}',
            ms=10,
        ),
    ]


def _calibrate() -> CalibrateDto:
    oracle_failed = StepResult(
        index=1,
        name="oracle: attacker cannot change victim email",
        is_oracle=True,
        status="failed",
        failed_assertions=["status: expected 401, got 204"],
        duration_ms=12,
    )
    oracle_passed = oracle_failed.model_copy(
        update={"status": "passed", "failed_assertions": [], "duration_ms": 10}
    )
    return CalibrateDto(
        exit_code=0,
        stopped_at="STABLE",
        runs=[
            TargetRun(
                target="vulnerable",
                run_no=1,
                status="failed",
                failed_step=1,
                failed_step_is_oracle=True,
                steps=[oracle_failed],
                exchange_seqs=[1],
            ),
            TargetRun(
                target="secure",
                run_no=1,
                status="passed",
                failed_step=None,
                failed_step_is_oracle=None,
                steps=[oracle_passed],
                exchange_seqs=[2],
            ),
        ],
        exchanges=_exchanges(),
        command=["exploitspec", "calibrate", "--format", "json", "spec.yaml"],
        exploitspec_version="0.2.0",
        duration_ms=2400,
    )


def _claim(text: str, *refs: str, unsupported: bool = False) -> Claim:
    return Claim(text=text, evidence_refs=list(refs), unsupported=unsupported)


LIST_ITEMS: list[ReportListItem] = [
    ReportListItem(
        id="VR-0001",
        title="Admin panel reachable without login",
        status="auto_closed",
        stage="done",
        verdict="not_reproduced",
        confidence="high",
        severity=None,
        cvss_score=None,
        duplicate_of=None,
        created_at=_at(0),
        updated_at=_at(6),
    ),
    ReportListItem(
        id="VR-0002",
        title="Any user can change another user's email",
        status="awaiting_review",
        stage="review",
        verdict="confirmed_fix_verified",
        confidence="high",
        severity="medium",
        cvss_score=6.5,
        duplicate_of=None,
        created_at=_at(10),
        updated_at=_at(19),
    ),
    ReportListItem(
        id="VR-0003",
        title="Book list leaks other users' secrets",
        status="processing",
        stage="reproduction",
        verdict=None,
        confidence=None,
        severity=None,
        cvss_score=None,
        duplicate_of=None,
        created_at=_at(20),
        updated_at=_at(22),
    ),
    ReportListItem(
        id="VR-0004",
        title=None,
        status="failed",
        stage="intake",
        verdict=None,
        confidence=None,
        severity=None,
        cvss_score=None,
        duplicate_of=None,
        created_at=_at(30),
        updated_at=_at(31),
    ),
]


def _empty_detail(item: ReportListItem, filename: str) -> ReportDetailResponse:
    return ReportDetailResponse(
        **item.model_dump(),
        filename=filename,
        original_md=REPORT_MD,
        facts=None,
        screening=None,
        duplicates=[],
        related=[],
        covered_by=[],
        attempts=[],
        repro=None,
        cvss=None,
        code_locations=[],
        verdict_detail=None,
        summary=None,
        evidence_index={},
        routing=None,
        decision=None,
        pr=None,
        error=None,
    )


def _facts() -> ReportFactsDto:
    return ReportFactsDto(
        title="Any user can change another user's email",
        vuln_class="bola",
        endpoints=[EndpointClaimOut(method="PUT", path="/users/v1/{username}/email")],
        required_role="authenticated_user",
        preconditions=["Two registered users"],
        steps=["Log in as user A", "PUT /users/v1/<user B>/email with a new email"],
        claimed_impact="Account takeover through email change",
        expected_secure_behavior="Return 401 or 403 when the username is not the caller",
        claimed_severity="High",
        claimed_cvss_vector=None,
        version_referenced=None,
        distinct_vulnerabilities=1,
        facts_text=None,
        model="fixture-small",
    )


def _screening() -> ScreeningDto:
    return ScreeningDto(
        decision="testable",
        out_of_scope_reason=None,
        needs_info_reason=None,
        reason="The claimed endpoint exists in VAmPI and the class is in scope.",
        mappings=[
            EndpointMapping(
                claimed_method="PUT",
                claimed_path="/users/v1/{username}/email",
                operation_id="api_views.users.update_email",
                method_matches=True,
            )
        ],
        decided_by="rule",
    )


def _cvss() -> CvssDto:
    return CvssDto(
        vector="CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:N/I:H/A:N",
        base_score=6.5,
        rating="medium",
        metrics=[
            CvssMetric(metric="AV", value="N", why="Reached over HTTP"),
            CvssMetric(metric="PR", value="L", why="Needs any logged-in user"),
            CvssMetric(metric="I", value="H", why="Changes another account's email"),
        ],
        claimed_severity="High",
    )


def _summary() -> SummaryDto:
    return SummaryDto(
        headline="Email change works on other users' accounts; fixed in secure mode",
        what_was_reported=[
            _claim("A user can change another user's email.", "facts"),
        ],
        what_was_tested=[
            _claim("PUT /users/v1/{username}/email as a second user.", "spec:2"),
        ],
        how_it_was_reproduced=[
            _claim("The oracle step failed on vulnerable VAmPI.", "step:2:1"),
        ],
        baseline_vs_candidate=[
            _claim("Secure VAmPI returned 401 in 3/3 runs.", "attempt:2"),
        ],
        duplicates_and_related=[
            _claim(
                "One related report about the password endpoint.", "related:VR-0001"
            ),
        ],
        severity=[_claim("CVSS 6.5 (medium).", "cvss")],
        responsible_code=[
            _claim("update_email does not compare the caller and username.", "code:1"),
            _claim("This sentence has no evidence.", unsupported=True),
        ],
        recommended_next_action="Approve and merge the regression test PR.",
        model="fixture-small",
    )


def _evidence() -> dict[str, EvidenceItemDto]:
    items = [
        EvidenceItemDto(
            ref="facts", kind="facts", label="Report facts", ui_anchor="#facts"
        ),
        EvidenceItemDto(
            ref="spec:2", kind="spec", label="Attempt 2 spec", ui_anchor="#attempt-2"
        ),
        EvidenceItemDto(
            ref="step:2:1",
            kind="step",
            label="Oracle step, attempt 2",
            ui_anchor="#attempt-2-step-1",
        ),
        EvidenceItemDto(
            ref="attempt:2", kind="attempt", label="Attempt 2", ui_anchor="#attempt-2"
        ),
        EvidenceItemDto(
            ref="related:VR-0001",
            kind="related",
            label="Related VR-0001",
            ui_anchor="#related",
        ),
        EvidenceItemDto(
            ref="cvss", kind="cvss", label="CVSS assessment", ui_anchor="#cvss"
        ),
        EvidenceItemDto(
            ref="code:1", kind="code", label="update_email", ui_anchor="#code-1"
        ),
    ]
    return {item.ref: item for item in items}


def _full_detail(item: ReportListItem) -> ReportDetailResponse:
    detail = _empty_detail(item, "email-change.md")
    return detail.model_copy(
        update={
            "facts": _facts(),
            "screening": _screening(),
            "related": [
                RelatedDto(
                    report_id="VR-0001",
                    score=0.71,
                    match_kind="semantic",
                    verdict="not_reproduced",
                    status="auto_closed",
                )
            ],
            "attempts": [
                AttemptSummaryDto(
                    attempt_no=1,
                    outcome="spec_error",
                    claim_check_passed=True,
                    stopped_at=None,
                    created_at=_at(13),
                ),
                AttemptSummaryDto(
                    attempt_no=2,
                    outcome="red_fix_verified",
                    claim_check_passed=True,
                    stopped_at="STABLE",
                    created_at=_at(15),
                ),
            ],
            "repro": ReproDto(
                outcome="red",
                final_attempt_no=2,
                fixed_in_candidate=True,
                attempts_used=2,
                last_error=None,
            ),
            "cvss": _cvss(),
            "code_locations": [
                CodeLocationDto(
                    file="api_views/users.py",
                    function="update_email",
                    start_line=120,
                    end_line=145,
                    role="handler",
                    why="Updates the email of the username in the path without checking the caller.",
                    rank=1,
                )
            ],
            "verdict_detail": VerdictDto(
                value="confirmed_fix_verified",
                confidence="high",
                rule_id="V8.6",
                reason=(
                    "Spec failed at oracle step 'oracle: attacker cannot change victim email' "
                    "on vulnerable VAmPI and passed 3/3 runs on secure VAmPI."
                ),
                evidence_refs=["step:2:1", "attempt:2"],
            ),
            "summary": _summary(),
            "evidence_index": _evidence(),
            "routing": RoutingDto(target="human", review_all=False),
        }
    )


REPORT_DETAILS: dict[str, ReportDetailResponse] = {
    "VR-0001": _empty_detail(LIST_ITEMS[0], "admin-panel.md").model_copy(
        update={
            "routing": RoutingDto(target="auto_close", review_all=False),
            "verdict_detail": VerdictDto(
                value="not_reproduced",
                confidence="high",
                rule_id="V8.3",
                reason="No claimed endpoint exists in VAmPI.",
                evidence_refs=["screening"],
            ),
        }
    ),
    "VR-0002": _full_detail(LIST_ITEMS[1]),
    "VR-0003": _empty_detail(LIST_ITEMS[2], "book-secrets.md"),
    "VR-0004": _empty_detail(LIST_ITEMS[3], "broken.md").model_copy(
        update={
            "error": ErrorDto(
                node="intake",
                message="Structured output failed after 2 retries",
                retryable=True,
            )
        }
    ),
}

ATTEMPT_DETAILS: dict[tuple[str, int], AttemptDetailResponse] = {
    ("VR-0002", 1): AttemptDetailResponse(
        attempt_no=1,
        yaml=SPEC_YAML.replace("A2", "A1"),
        outcome="spec_error",
        claim_check=_claim_check(),
        validation=_validation_ok(),
        calibrate=None,
        exchanges=[],
    ),
    ("VR-0002", 2): AttemptDetailResponse(
        attempt_no=2,
        yaml=SPEC_YAML,
        outcome="red_fix_verified",
        claim_check=_claim_check(),
        validation=_validation_ok(),
        calibrate=_calibrate(),
        exchanges=_exchanges(),
    ),
}


def report_stats() -> ReportStatsResponse:
    """Counts derived from the fixture list."""
    statuses = [item.status for item in LIST_ITEMS]
    by_verdict: dict[Any, int] = {}
    for item in LIST_ITEMS:
        if item.verdict:
            by_verdict[item.verdict] = by_verdict.get(item.verdict, 0) + 1
    return ReportStatsResponse(
        total=len(LIST_ITEMS),
        processing=statuses.count("processing"),
        awaiting_review=statuses.count("awaiting_review"),
        auto_closed=statuses.count("auto_closed"),
        approved=statuses.count("approved_pr_opened")
        + statuses.count("approved_closed"),
        rejected=statuses.count("rejected"),
        failed=statuses.count("failed"),
        by_verdict=by_verdict,
    )


def report_events(report_id: str) -> list[ReportEvent]:
    """A short canned event stream in the technical_plan §10.3 envelope."""
    common = {"report_id": report_id, "node": None}
    return [
        StatusChangedEvent(
            id=1,
            ts=_at(10),
            kind="status_changed",
            payload=StatusChangedPayload.model_validate(
                {"from": None, "to": "processing"}
            ),
            **common,
        ),
        StageStartedEvent(
            id=2,
            ts=_at(10),
            kind="stage_started",
            payload=StagePayload(stage="intake"),
            **{**common, "node": "intake"},
        ),
        LlmCallEvent(
            id=3,
            ts=_at(11),
            kind="llm_call",
            payload=LlmCallPayload(
                tier="small",
                model="fixture-small",
                tokens_in=1200,
                tokens_out=310,
                latency_ms=2100,
                langsmith_run_url=None,
            ),
            **{**common, "node": "intake"},
        ),
        StageFinishedEvent(
            id=4,
            ts=_at(11),
            kind="stage_finished",
            payload=StagePayload(stage="intake", duration_ms=2400),
            **{**common, "node": "intake"},
        ),
        StageStartedEvent(
            id=5,
            ts=_at(12),
            kind="stage_started",
            payload=StagePayload(stage="reproduction"),
            **{**common, "node": "reproduction"},
        ),
        ToolCallEvent(
            id=6,
            ts=_at(14),
            kind="tool_call",
            payload=ToolCallPayload(
                tool="calibrate_spec", args_preview="version: 1\nid: VR-0002-A2 ..."
            ),
            **{**common, "node": "reproduction"},
        ),
        ToolResultEvent(
            id=7,
            ts=_at(15),
            kind="tool_result",
            payload=ToolResultPayload(
                tool="calibrate_spec", ok=True, summary="outcome=red_fix_verified"
            ),
            **{**common, "node": "reproduction"},
        ),
        AttemptRecordedEvent(
            id=8,
            ts=_at(15),
            kind="attempt_recorded",
            payload=AttemptRecordedPayload(attempt_no=2, outcome="red_fix_verified"),
            **{**common, "node": "reproduction"},
        ),
        StageFinishedEvent(
            id=9,
            ts=_at(15),
            kind="stage_finished",
            payload=StagePayload(stage="reproduction", duration_ms=180000),
            **{**common, "node": "reproduction"},
        ),
        VerdictEvent(
            id=10,
            ts=_at(17),
            kind="verdict",
            payload=VerdictPayload(
                value="confirmed_fix_verified", confidence="high", rule_id="V8.6"
            ),
            **{**common, "node": "decide_verdict"},
        ),
        RoutingEvent(
            id=11,
            ts=_at(19),
            kind="routing",
            payload=RoutingDto(target="human", review_all=False),
            **{**common, "node": "review_routing"},
        ),
        StatusChangedEvent(
            id=12,
            ts=_at(19),
            kind="status_changed",
            payload=StatusChangedPayload.model_validate(
                {"from": "processing", "to": "awaiting_review"}
            ),
            **common,
        ),
    ]


def pr_status() -> PrStatusResponse:
    return PrStatusResponse(
        pr_url="https://github.com/Maaz-319/VAmPI/pull/1",
        state="open",
        checks="pending",
        checks_url=None,
        fetched_at=datetime.now(UTC),
    )


def settings_response(review_all: bool = False) -> SettingsResponse:
    return SettingsResponse(review_all=review_all, updated_at=datetime.now(UTC))


EVAL_LATEST: dict[str, Any] = {
    "generated_at": "2026-12-05T09:00:00Z",
    "eval_version": "fixture000",
    "outdated_versions": [],
    "dataset": {"name": "vrpipe-eval-v1", "n": 40, "labels_sha": "fixture"},
    "env": {
        "models": {
            "small": "fixture-small",
            "large": "fixture-large",
            "judge": "fixture-judge",
        },
        "exploitspec": "0.2.0",
        "vampi_commit": "fixture",
    },
    "experiments": [
        {
            "key": "full_rag_on",
            "runs": [
                {
                    "run": 1,
                    "complete": 40,
                    "infra_errors": 0,
                    "failed": 0,
                    "ran_by": ["MB"],
                }
            ],
            "metrics": {
                "verdict_accuracy": {"mean": 0.8, "min": 0.775, "max": 0.825, "n": 40}
            },
            "confusion": {
                "labels": ["confirmed_fix_verified", "not_reproduced"],
                "matrix": [[10, 2], [1, 27]],
            },
            "subset_no_history": {
                "verdict_accuracy": {"mean": 0.76, "min": 0.73, "max": 0.79, "n": 33}
            },
        }
    ],
    "paired": [
        {
            "report_id": "E-001",
            "category": "real",
            "expected": "confirmed_fix_verified",
            "results": {"full_rag_on": ["confirmed_fix_verified"] * 3},
        }
    ],
}
