from pathlib import Path
from typing import Any

import yaml

from app.agent.openapi_index import OpenApiOperation, load_operations
from app.config import settings


def vampi_spec_path() -> Path:
    return Path(settings.VAMPI_DIR) / "openapi_specs" / "openapi3.yml"


def vampi_operations() -> list[OpenApiOperation]:
    return load_operations(vampi_spec_path())


def operation_details(operation_id: str) -> dict[str, Any]:
    """Return one operation's path, method, parameters, request body and responses."""
    try:
        spec = yaml.safe_load(vampi_spec_path().read_text(encoding="utf-8"))
    except OSError:
        return {"error": "the OpenAPI spec is not available"}
    for route, item in (spec.get("paths") or {}).items():
        for method, operation in (item or {}).items():
            if not isinstance(operation, dict):
                continue
            if operation.get("operationId") == operation_id:
                return {
                    "operation_id": operation_id,
                    "method": method.upper(),
                    "path": route,
                    "parameters": operation.get("parameters", []),
                    "request_body": operation.get("requestBody"),
                    "responses": sorted((operation.get("responses") or {}).keys()),
                }
    return {"error": f"unknown operation_id {operation_id}"}
