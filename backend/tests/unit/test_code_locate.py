from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import create_autospec, patch

import pytest

from app.agent.code_locate import (
    code_files,
    function_span,
    with_ast_lines,
    without_unknown_chunks,
)
from app.agent.llm import StructuredResult
from app.agent.nodes import triage
from app.agent.schemas.domain import EndpointMapping, ReportFacts
from app.agent.schemas.llm import (
    CodeLocateNoRagOut,
    CodeLocateOut,
    CodeLocationNoRagOut,
    CodeLocationOut,
)
from app.rag.runtime import RagStore
from app.rag.types import CODE, Hit

SOURCE = """def get_by_title(title):
    return title


class Books:
    def create(self, title):
        return title
"""


def _hit(chunk_id: str, file: str, qualname: str) -> Hit:
    return Hit(
        chunk_id=chunk_id,
        payload="source",
        metadata={
            "file": file,
            "qualname": qualname,
            "start_line": 3,
            "end_line": 9,
            "kind": "function",
            "operation_id": "api_views.books.get_by_title",
        },
        score=1.0,
    )


def _facts() -> ReportFacts:
    return ReportFacts(
        title="BOLA on another user's book",
        vuln_class="bola",
        endpoints=[],
        required_role="authenticated_user",
        preconditions=[],
        steps=[],
        claimed_impact="read another user's book",
        expected_secure_behavior="404",
        claimed_severity=None,
        claimed_cvss_vector=None,
        version_referenced=None,
        distinct_vulnerabilities=1,
        model="fake",
    )


def test_unknown_chunk_ids_and_repeats_are_dropped() -> None:
    candidates = {
        "code:api_views/books.py:get_by_title": _hit(
            "code:api_views/books.py:get_by_title",
            "api_views/books.py",
            "get_by_title",
        ),
        "code:api_views/books.py:create": _hit(
            "code:api_views/books.py:create", "api_views/books.py", "Books.create"
        ),
    }
    answer = [
        CodeLocationOut(
            chunk_id="code:api_views/books.py:get_by_title",
            role="handler",
            why="serves the request",
        ),
        CodeLocationOut(chunk_id="code:made/up.py:nothing", role="helper", why="nope"),
        CodeLocationOut(
            chunk_id="code:api_views/books.py:create",
            role="model",
            why="writes the row",
        ),
        CodeLocationOut(
            chunk_id="code:api_views/books.py:get_by_title",
            role="handler",
            why="repeated",
        ),
    ]

    mapped = without_unknown_chunks(answer, candidates)

    assert [location.function for location in mapped] == [
        "get_by_title",
        "Books.create",
    ]
    assert [location.rank for location in mapped] == [1, 2]
    assert mapped[0].file == "api_views/books.py"
    assert mapped[0].start_line == 3
    assert mapped[0].end_line == 9
    assert mapped[0].role == "handler"


def test_unlisted_files_and_missing_functions_are_dropped(
    tmp_path: Path,
) -> None:
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "books.py").write_text(SOURCE, encoding="utf-8")
    answer = [
        CodeLocationNoRagOut(
            file="api/books.py",
            function="get_by_title",
            role="handler",
            why="serves it",
        ),
        CodeLocationNoRagOut(
            file="api/books.py", function="Books.create", role="model", why="writes"
        ),
        CodeLocationNoRagOut(
            file="api/books.py", function="missing", role="helper", why="not there"
        ),
        CodeLocationNoRagOut(
            file="api/other.py",
            function="get_by_title",
            role="helper",
            why="not listed",
        ),
    ]

    mapped = with_ast_lines(answer, tmp_path, {"api/books.py"})

    assert [(item.function, item.start_line, item.end_line) for item in mapped] == [
        ("get_by_title", 1, 2),
        ("Books.create", 6, 7),
    ]
    assert [item.rank for item in mapped] == [1, 2]


def test_function_span_reads_module_functions_and_methods(tmp_path: Path) -> None:
    path = tmp_path / "books.py"
    path.write_text(SOURCE, encoding="utf-8")

    assert function_span(path, "get_by_title") == (1, 2)
    assert function_span(path, "Books.create") == (6, 7)
    assert function_span(path, "Books") == (5, 7)
    assert function_span(path, "get_by_title_missing") is None
    assert function_span(path, "Books.missing") is None
    assert function_span(tmp_path / "absent.py", "get_by_title") is None


def test_function_span_survives_a_broken_file(tmp_path: Path) -> None:
    path = tmp_path / "broken.py"
    path.write_text("def (:\n", encoding="utf-8")

    assert function_span(path, "anything") is None


def test_code_files_lists_python_files_in_order(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "b.py").write_text("", encoding="utf-8")
    (tmp_path / "sub" / "a.py").write_text("", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("", encoding="utf-8")

    assert code_files(tmp_path) == ["b.py", "sub/a.py"]
    assert code_files(tmp_path / "missing") == []


def test_mapped_operations_skips_unmapped_and_repeats() -> None:
    screening = triage.Screening(
        decision="testable",
        out_of_scope_reason=None,
        needs_info_reason=None,
        reason="r",
        mappings=[
            EndpointMapping(
                claimed_method="GET",
                claimed_path="/books/v1/{book_title}",
                operation_id="api_views.books.get_by_title",
                method_matches=True,
            ),
            EndpointMapping(
                claimed_method="GET",
                claimed_path="/books/v1/{book_title}",
                operation_id="api_views.books.get_by_title",
                method_matches=True,
            ),
            EndpointMapping(
                claimed_method="GET",
                claimed_path="/nope",
                operation_id=None,
                method_matches=False,
            ),
        ],
        decided_by="rule",
    )

    assert triage.mapped_operations(screening) == [
        {
            "operation_id": "api_views.books.get_by_title",
            "method": "GET",
            "path": "/books/v1/{book_title}",
        }
    ]


async def test_rag_off_names_the_file_list_and_fills_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "api").mkdir()
    (tmp_path / "api" / "books.py").write_text(SOURCE, encoding="utf-8")
    monkeypatch.setattr(triage.settings, "VAMPI_DIR", str(tmp_path))
    answer = CodeLocateNoRagOut(
        locations=[
            CodeLocationNoRagOut(
                file="api/books.py",
                function="get_by_title",
                role="handler",
                why="serves the request",
            )
        ]
    )
    seen: list[str] = []

    async def fake_structured(
        tier: str, schema: type[Any], *, system: str, user: str, node: str
    ) -> StructuredResult[Any]:
        seen.append(user)
        return StructuredResult(answer, "fake", 0, 0, 0)

    with (
        patch.object(triage, "structured", fake_structured),
        patch.object(triage, "emit_llm_call", autospec=True),
    ):
        found = await triage.locate_without_code(
            _facts(),
            [
                {
                    "operation_id": "api_views.books.get_by_title",
                    "method": "GET",
                    "path": "/books/v1/{book_title}",
                }
            ],
        )

    assert [(item.file, item.function, item.start_line) for item in found] == [
        ("api/books.py", "get_by_title", 1)
    ]
    assert "<file_list>" in seen[0]
    assert "api/books.py" in seen[0]
    assert "<operations>" in seen[0]


def _code_store(handlers: list[Hit], related: list[Hit]) -> Any:
    store = create_autospec(RagStore, instance=True)
    store.collections = {CODE: SimpleNamespace(k=5)}
    store.get_by_filter.return_value = handlers
    store.search.return_value = related
    return store


async def test_rag_on_skips_handler_chunks_in_search_and_ranks_both() -> None:
    handler = _hit("code:vampi:get_by_title", "api_views/books.py", "get_by_title")
    related = _hit("code:vampi:Book.json", "models/books_model.py", "Book.json")
    store = _code_store([handler], [related])
    answer = CodeLocateOut(
        locations=[
            CodeLocationOut(chunk_id=handler.chunk_id, role="handler", why="serves"),
            CodeLocationOut(chunk_id=related.chunk_id, role="model", why="exposes"),
        ]
    )
    seen: list[str] = []

    async def fake_structured(
        tier: str, schema: type[Any], *, system: str, user: str, node: str
    ) -> StructuredResult[Any]:
        seen.append(user)
        return StructuredResult(answer, "fake", 0, 0, 0)

    with (
        patch.object(triage, "structured", fake_structured),
        patch.object(triage, "emit_llm_call", autospec=True),
    ):
        found = await triage.locate_with_code(
            store,
            _facts(),
            [{"operation_id": "api_views.books.get_by_title"}],
        )

    assert store.search.call_args.kwargs["exclude_ids"] == {handler.chunk_id}
    assert [item.function for item in found] == ["get_by_title", "Book.json"]
    assert handler.chunk_id in seen[0]
    assert related.chunk_id in seen[0]


async def test_rag_on_without_candidates_makes_no_model_call() -> None:
    store = _code_store([], [])

    with patch.object(triage, "structured", autospec=True) as structured:
        found = await triage.locate_with_code(
            store,
            _facts(),
            [{"operation_id": "api_views.books.get_by_title"}],
        )

    assert found == []
    structured.assert_not_called()
