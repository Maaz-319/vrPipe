from dataclasses import dataclass
from pathlib import Path
from typing import get_args
from urllib.parse import urlsplit

import yaml

from app.agent.schemas.domain import EndpointMapping
from app.agent.schemas.enums import HttpMethod

OPENAPI_FILE = Path("openapi_specs") / "openapi3.yml"
HTTP_METHODS = {method.lower(): method for method in get_args(HttpMethod)}


@dataclass(frozen=True)
class OpenApiOperation:
    operation_id: str
    method: HttpMethod
    path: str


@dataclass(frozen=True)
class ClaimMatch:
    """A claimed endpoint's mapping, and whether it counts as an existing VAmPI endpoint."""

    mapping: EndpointMapping
    mapped: bool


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


def map_claim(
    method: HttpMethod | None, path: str, operations: list[OpenApiOperation]
) -> ClaimMatch:
    """Map one claimed endpoint to a VAmPI operation (technical_plan §6.2).

    A claim is mapped when its path exists and its method exists on that path.
    A claim without a method is mapped when the path exists, and gets an
    operation only if the path has exactly one.
    """
    normalized = normalize_path(path)
    candidates = [op for op in operations if path_matches(op.path, normalized)]
    same_method = [op for op in candidates if op.method == method]
    single = candidates[0] if len(candidates) == 1 else None
    if method is not None and same_method:
        operation, method_matches, mapped = same_method[0], True, True
    elif method is not None:
        operation, method_matches, mapped = single, False, False
    else:
        operation, method_matches = single, single is not None
        mapped = bool(candidates)
    return ClaimMatch(
        EndpointMapping(
            claimed_method=method,
            claimed_path=path,
            operation_id=operation.operation_id if operation else None,
            method_matches=method_matches,
        ),
        mapped,
    )


def normalize_path(raw: str) -> str:
    """Strip scheme, host, query and fragment, collapse `//` and drop the trailing `/`."""
    return "/" + "/".join(_segments(raw.split("#")[0]))


def path_matches(template: str, actual: str) -> bool:
    """Compare an OpenAPI path template with a spec path, treating `{param}` as any segment."""
    template_segments = _segments(template)
    actual_segments = _segments(actual)
    if len(template_segments) != len(actual_segments):
        return False
    for expected, given in zip(template_segments, actual_segments, strict=True):
        if expected.startswith("{") and expected.endswith("}"):
            continue
        if expected != given:
            return False
    return True


def _segments(path: str) -> list[str]:
    split = urlsplit(path)
    cleaned = split.path if split.scheme or split.netloc else path
    return [segment for segment in cleaned.split("?")[0].split("/") if segment]
