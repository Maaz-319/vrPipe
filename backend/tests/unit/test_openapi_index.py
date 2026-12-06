from pathlib import Path

import pytest

from app.agent.openapi_index import OpenApiOperation, handler_location, load_operations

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
