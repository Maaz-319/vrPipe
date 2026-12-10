from pathlib import Path

import pytest

from app.agent.openapi_index import (
    OpenApiOperation,
    handler_location,
    load_operations,
    map_claim,
    normalize_path,
)
from app.agent.schemas.domain import EndpointMapping
from app.agent.schemas.enums import HttpMethod

SPEC = """
openapi: 3.0.1
paths:
  /users/v1/{username}:
    parameters:
      - name: username
        in: path
    get:
      operationId: api_views.users.get_by_username
    delete:
      operationId: api_views.users.delete_user
  /me:
    get:
        security:
          - bearerAuth: []
        operationId: api_views.users.me
  /health:
    get:
      summary: no operation id
"""


def test_load_operations_reads_methods_with_operation_ids(tmp_path: Path) -> None:
    spec = tmp_path / "openapi3.yml"
    spec.write_text(SPEC)

    assert load_operations(spec) == [
        OpenApiOperation(
            "api_views.users.get_by_username", "GET", "/users/v1/{username}"
        ),
        OpenApiOperation(
            "api_views.users.delete_user", "DELETE", "/users/v1/{username}"
        ),
        OpenApiOperation("api_views.users.me", "GET", "/me"),
    ]


def test_handler_location_maps_module_path_to_file() -> None:
    assert handler_location("api_views.users.get_by_username") == (
        "api_views/users.py",
        "get_by_username",
    )


def test_handler_location_rejects_an_id_without_a_module() -> None:
    with pytest.raises(ValueError, match="no module part"):
        handler_location("get_by_username")


OPERATIONS = [
    OpenApiOperation("users.get", "GET", "/users/v1/{username}"),
    OpenApiOperation("users.delete", "DELETE", "/users/v1/{username}"),
    OpenApiOperation("books.get", "GET", "/books/v1/{book_title}"),
]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("http://vampi.example.test/books/v1/x?debug=1", "/books/v1/x"),
        ("/users//v1/alice/", "/users/v1/alice"),
        ("/me#top", "/me"),
        ("/", "/"),
    ],
)
def test_normalize_path(raw: str, expected: str) -> None:
    assert normalize_path(raw) == expected


@pytest.mark.parametrize(
    ("method", "path", "operation_id", "method_matches", "mapped"),
    [
        (None, "/nope/v1", None, False, False),
        ("DELETE", "/users/v1/{username}", "users.delete", True, True),
        ("DELETE", "http://host/users/v1/alice/", "users.delete", True, True),
        ("DELETE", "/books/v1/{book_title}", "books.get", False, False),
        ("PUT", "/users/v1/alice", None, False, False),
        (None, "/books/v1/x", "books.get", True, True),
        (None, "/users/v1/alice", None, False, True),
    ],
)
def test_map_claim(
    method: HttpMethod | None,
    path: str,
    operation_id: str | None,
    method_matches: bool,
    mapped: bool,
) -> None:
    match = map_claim(method, path, OPERATIONS)

    assert match.mapping == EndpointMapping(
        claimed_method=method,
        claimed_path=path,
        operation_id=operation_id,
        method_matches=method_matches,
    )
    assert match.mapped is mapped
