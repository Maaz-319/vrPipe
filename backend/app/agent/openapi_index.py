from dataclasses import dataclass
from pathlib import Path
from typing import get_args

import yaml

from app.agent.schemas.enums import HttpMethod

OPENAPI_FILE = Path("openapi_specs") / "openapi3.yml"
HTTP_METHODS = {method.lower(): method for method in get_args(HttpMethod)}


@dataclass(frozen=True)
class OpenApiOperation:
    operation_id: str
    method: HttpMethod
    path: str


def load_operations(spec_path: Path) -> list[OpenApiOperation]:
    """Read every operation that has an operationId from an OpenAPI 3 file."""
    spec = yaml.safe_load(spec_path.read_text(encoding="utf-8"))
    operations: list[OpenApiOperation] = []
    for path, item in (spec.get("paths") or {}).items():
        for key, operation in (item or {}).items():
            method = HTTP_METHODS.get(key)
            if method is None or not isinstance(operation, dict):
                continue
            operation_id = operation.get("operationId")
            if isinstance(operation_id, str):
                operations.append(OpenApiOperation(operation_id, method, path))
    return operations


def handler_location(operation_id: str) -> tuple[str, str]:
    """Map a Connexion operationId `pkg.module.function` to its file and function name."""
    module, _, function = operation_id.rpartition(".")
    if not module or not function:
        raise ValueError(f"Operation ID {operation_id!r} has no module part")
    return f"{module.replace('.', '/')}.py", function
