from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from pathlib import Path
from typing import Any

import httpx2
import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from openai import BadRequestError, RateLimitError
from pydantic import BaseModel, Field

from app.agent.llm import StructuredResult
from app.agent.nodes import intake, reproduction, screening
from app.agent.nodes import routing as routing_node
from app.agent.nodes import summary as summary_node
from app.agent.openapi_index import OpenApiOperation
from app.agent.schemas.llm import (
    EndpointClaimOut,
    ReportFactsOut,
    ScreeningOut,
    SummaryOut,
)
from app.rag.collections import collection_configs
from app.rag.loaders import FileLoader
from app.rag.pipeline import IngestStats
from app.rag.types import Chunk, CollectionConfig, Hit

SYNTHETIC_MODEL = "synthetic"
OFFLINE_OPERATION = OpenApiOperation(
    "api_views.books.get_by_title", "GET", "/books/v1/{book_title}"
)
OFFLINE_ANSWERS: dict[type[BaseModel], BaseModel] = {
    ReportFactsOut: ReportFactsOut(
        title="Read another user's book",
        vuln_class="bola",
        endpoints=[EndpointClaimOut(method="GET", path="/books/v1/{book_title}")],
        required_role="authenticated_user",
        preconditions=[],
        steps=[],
        claimed_impact="",
        expected_secure_behavior="",
        claimed_severity=None,
        claimed_cvss_vector=None,
        version_referenced=None,
        distinct_vulnerabilities=1,
    ),
    ScreeningOut: ScreeningOut(
        decision="testable",
        out_of_scope_reason=None,
        needs_info_reason=None,
        reason="offline",
    ),
    SummaryOut: SummaryOut(
        headline="offline",
        what_was_reported=[],
        what_was_tested=[],
        how_it_was_reproduced=[],
        baseline_vs_candidate=[],
        duplicates_and_related=[],
        severity=[],
        responsible_code=[],
        recommended_next_action="offline",
    ),
}


class ToolCallingFake(GenericFakeChatModel):
    seen: list[list[BaseMessage]] = Field(default_factory=list)
    rejections: int = 0
    transport_failures: int = 0

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ToolCallingFake":
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.seen.append(list(messages))
        if self.transport_failures:
            self.transport_failures -= 1
            raise RateLimitError(
                "Error code: 429 - rate limited",
                response=httpx2.Response(
                    429, request=httpx2.Request("POST", "http://x")
                ),
                body=None,
            )
        if self.rejections:
            self.rejections -= 1
            raise BadRequestError(
                "Error code: 400 - tool call validation failed: missing properties",
                response=httpx2.Response(
                    400, request=httpx2.Request("POST", "http://x")
                ),
                body=None,
            )
        return super()._generate(messages, stop, run_manager, **kwargs)


def synthetic_collections() -> dict[str, CollectionConfig]:
    """The four collection configs, embedded with the synthetic test model."""
    return collection_configs(
        SYNTHETIC_MODEL,
        playbook_loader=FileLoader(Path("unused"), "*.md"),
        code_loader=FileLoader(Path("unused"), "*.py"),
        saved_spec_payload=lambda doc: doc.text,
        operation_ids={},
    )


class RecordingStore:
    """A RAG store that finds nothing and records every upsert."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[Chunk], bool]] = []
        self._collections = synthetic_collections()

    @property
    def collections(self) -> Mapping[str, CollectionConfig]:
        return self._collections

    async def apply_chunks(
        self, collection: str, chunks: list[Chunk], *, prune: bool
    ) -> IngestStats:
        self.calls.append((collection, chunks, prune))
        return {"added": len(chunks), "updated": 0, "unchanged": 0, "deleted": 0}

    async def search(
        self,
        collection: str,
        query: str,
        *,
        k: int | None = None,
        filters: dict | None = None,
        min_score: float | None = None,
        exclude_ids: AbstractSet[str] = frozenset(),
    ) -> list[Hit]:
        return []

    async def get_by_filter(self, collection: str, filters: dict) -> list[Hit]:
        return []


@pytest.fixture
def rag_store() -> RecordingStore:
    return RecordingStore()


@pytest.fixture
def offline_reproduction(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real reproduction node with a model that stops at once and no VAmPI operations, so the full graph runs without an LLM or the VAmPI files."""
    monkeypatch.setattr(
        reproduction,
        "get_model",
        lambda tier: GenericFakeChatModel(messages=iter([AIMessage(content="done")])),
    )
    monkeypatch.setattr(reproduction, "vampi_operations", list)


async def _offline_structured(
    tier: str, schema: type[BaseModel], *, system: str, user: str, node: str
) -> StructuredResult[BaseModel]:
    return StructuredResult(OFFLINE_ANSWERS[schema], "offline", 0, 0, 0)


@pytest.fixture
def offline_intake_screening(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real intake and screening nodes with canned LLM answers for a testable BOLA report, so the full graph runs without an LLM or the VAmPI files."""
    monkeypatch.setattr(intake, "structured", _offline_structured)
    monkeypatch.setattr(screening, "structured", _offline_structured)
    monkeypatch.setattr(screening, "vampi_operations", lambda: [OFFLINE_OPERATION])


@pytest.fixture
def offline_summary(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real summary node with a canned answer, so the full graph runs without an LLM."""
    monkeypatch.setattr(summary_node, "structured", _offline_structured)


async def _review_all_off(config: object) -> bool:
    return False


@pytest.fixture
def offline_review_all(monkeypatch: pytest.MonkeyPatch) -> None:
    """The real review_routing node with `review_all` off, so the full graph runs without Postgres."""
    monkeypatch.setattr(routing_node, "read_review_all", _review_all_off)
