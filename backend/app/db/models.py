from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Column,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.agent.schemas.enums import (
    AttemptOutcome,
    Confidence,
    DecisionAction,
    ReportSource,
    Severity,
    Stage,
    Status,
    Verdict,
    VulnClass,
)

JsonObject = dict[str, Any]
JsonList = list[dict[str, Any]]


def _created_at() -> Any:
    return Field(
        default=None,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs={"server_default": func.now(), "nullable": False},
    )


def _optional_ts() -> Any:
    return Field(default=None, sa_type=DateTime(timezone=True))


def _jsonb() -> Any:
    return Field(default=None, sa_type=JSONB)


def _text(*, nullable: bool = True) -> Any:
    return Field(default=None, sa_type=String, nullable=nullable)


def _report_fk() -> Any:
    return Field(
        sa_column=Column(
            String, ForeignKey("reports.id", ondelete="CASCADE"), nullable=False
        )
    )


class Report(SQLModel, table=True):
    __tablename__ = "reports"  # pyright: ignore[reportAssignmentType]
    __table_args__ = (
        Index("ix_reports_status", "status"),
        Index("ix_reports_created_at", "created_at"),
    )

    id: str = Field(primary_key=True, sa_type=String)
    title: str | None = _text()
    filename: str | None = _text()
    original_md: str = Field(sa_type=String)
    source: ReportSource = Field(sa_type=String)
    status: Status = Field(sa_type=String)
    stage: Stage | None = _text()
    verdict: Verdict | None = _text()
    confidence: Confidence | None = _text()
    verdict_rule_id: str | None = _text()
    cvss_vector: str | None = _text()
    cvss_score: float | None = None
    severity: Severity | None = _text()
    facts: JsonObject | None = _jsonb()
    screening: JsonObject | None = _jsonb()
    summary: JsonObject | None = _jsonb()
    code_locations: JsonList | None = _jsonb()
    duplicates: JsonList | None = _jsonb()
    related: JsonList | None = _jsonb()
    covered_by: JsonList | None = _jsonb()
    review_all_at_routing: bool | None = None
    decision: DecisionAction | None = _text()
    decision_reason: str | None = _text()
    decided_at: datetime | None = _optional_ts()
    pr_url: str | None = _text()
    pr_number: int | None = None
    error: str | None = _text()
    created_at: datetime | None = _created_at()
    updated_at: datetime | None = _created_at()


class SpecAttemptRow(SQLModel, table=True):
    __tablename__ = "spec_attempts"  # pyright: ignore[reportAssignmentType]
    __table_args__ = (
        UniqueConstraint(
            "report_id", "attempt_no", name="uq_spec_attempts_report_attempt"
        ),
    )

    id: int | None = Field(default=None, primary_key=True)
    report_id: str = _report_fk()
    attempt_no: int
    yaml: str = Field(sa_type=String)
    prechecks: JsonObject | None = _jsonb()
    claim_check: JsonObject | None = _jsonb()
    calibrate_result: JsonObject | None = _jsonb()
    exchanges: JsonList | None = _jsonb()
    outcome: AttemptOutcome = Field(sa_type=String)
    exit_code: int | None = None
    duration_ms: int | None = None
    created_at: datetime | None = _created_at()


class AuditEvent(SQLModel, table=True):
    __tablename__ = "audit_events"  # pyright: ignore[reportAssignmentType]
    __table_args__ = (Index("ix_audit_events_report_id_id", "report_id", "id"),)

    id: int | None = Field(
        default=None,
        sa_column=Column(BigInteger, Identity(always=True), primary_key=True),
    )
    report_id: str = _report_fk()
    ts: datetime | None = _created_at()
    kind: str = Field(sa_type=String)
    node: str | None = _text()
    payload: JsonObject | None = _jsonb()
    model: str | None = _text()
    tokens_in: int | None = None
    tokens_out: int | None = None


class SavedSpec(SQLModel, table=True):
    __tablename__ = "saved_specs"  # pyright: ignore[reportAssignmentType]

    id: str = Field(primary_key=True, sa_type=String)
    report_id: str = _report_fk()
    vuln_class: VulnClass = Field(sa_type=String)
    operation_ids: list[str] = Field(
        default_factory=list, sa_column=Column(ARRAY(String), nullable=False)
    )
    methods: list[str] = Field(
        default_factory=list, sa_column=Column(ARRAY(String), nullable=False)
    )
    yaml: str = Field(sa_type=String)
    approved_at: datetime | None = _optional_ts()
    pr_url: str | None = _text()


class AppSetting(SQLModel, table=True):
    __tablename__ = "app_settings"  # pyright: ignore[reportAssignmentType]

    key: str = Field(primary_key=True, sa_type=String)
    value: Any = Field(sa_column=Column(JSONB, nullable=False))
    updated_at: datetime | None = _created_at()
