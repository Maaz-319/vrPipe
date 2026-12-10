from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, RootModel, computed_field

from app.agent.schemas.domain import Routing
from app.agent.schemas.enums import (
    TERMINAL_STATUSES,
    AttemptOutcome,
    Confidence,
    DecisionAction,
    Stage,
    Status,
    Tier,
    Verdict,
)
from app.schemas.reports import ErrorDto

EventKind = Literal[
    "stage_started",
    "stage_finished",
    "llm_call",
    "tool_call",
    "tool_result",
    "retrieval",
    "attempt_recorded",
    "injection_flag",
    "verdict",
    "routing",
    "status_changed",
    "human_action",
    "pr_opened",
    "error",
]


class StagePayload(BaseModel):
    stage: Stage
    duration_ms: int | None = None


class LlmCallPayload(BaseModel):
    tier: Tier
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    langsmith_run_url: str | None


class ToolCallPayload(BaseModel):
    tool: str
    args_preview: str = Field(max_length=300)


class ToolResultPayload(BaseModel):
    tool: str
    ok: bool
    summary: str


class RetrievalPayload(BaseModel):
    collection: str
    chunk_ids: list[str]
    scores: list[float]


class AttemptRecordedPayload(BaseModel):
    attempt_no: int
    outcome: AttemptOutcome


class InjectionFlagPayload(BaseModel):
    pattern: str
    location: str


class VerdictPayload(BaseModel):
    value: Verdict
    confidence: Confidence
    rule_id: str


class StatusChangedPayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: Status | None = Field(alias="from")
    to: Status

    @computed_field
    @property
    def terminal(self) -> bool:
        return self.to in TERMINAL_STATUSES


class HumanActionPayload(BaseModel):
    action: DecisionAction
    reason: str | None = None


class PrOpenedPayload(BaseModel):
    url: str
    number: int


class EventBase(BaseModel):
    id: int
    report_id: str
    ts: datetime
    node: str | None


class StageStartedEvent(EventBase):
    kind: Literal["stage_started"]
    payload: StagePayload


class StageFinishedEvent(EventBase):
    kind: Literal["stage_finished"]
    payload: StagePayload


class LlmCallEvent(EventBase):
    kind: Literal["llm_call"]
    payload: LlmCallPayload


class ToolCallEvent(EventBase):
    kind: Literal["tool_call"]
    payload: ToolCallPayload


class ToolResultEvent(EventBase):
    kind: Literal["tool_result"]
    payload: ToolResultPayload


class RetrievalEvent(EventBase):
    kind: Literal["retrieval"]
    payload: RetrievalPayload


class AttemptRecordedEvent(EventBase):
    kind: Literal["attempt_recorded"]
    payload: AttemptRecordedPayload


class InjectionFlagEvent(EventBase):
    kind: Literal["injection_flag"]
    payload: InjectionFlagPayload


class VerdictEvent(EventBase):
    kind: Literal["verdict"]
    payload: VerdictPayload


class RoutingEvent(EventBase):
    kind: Literal["routing"]
    payload: Routing


class StatusChangedEvent(EventBase):
    kind: Literal["status_changed"]
    payload: StatusChangedPayload


class HumanActionEvent(EventBase):
    kind: Literal["human_action"]
    payload: HumanActionPayload


class PrOpenedEvent(EventBase):
    kind: Literal["pr_opened"]
    payload: PrOpenedPayload


class ErrorEvent(EventBase):
    kind: Literal["error"]
    payload: ErrorDto


ReportEvent = Annotated[
    StageStartedEvent
    | StageFinishedEvent
    | LlmCallEvent
    | ToolCallEvent
    | ToolResultEvent
    | RetrievalEvent
    | AttemptRecordedEvent
    | InjectionFlagEvent
    | VerdictEvent
    | RoutingEvent
    | StatusChangedEvent
    | HumanActionEvent
    | PrOpenedEvent
    | ErrorEvent,
    Field(discriminator="kind"),
]


class ReportEventEnvelope(RootModel[ReportEvent]):
    pass
