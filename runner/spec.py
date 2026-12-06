import copy
import re
from typing import Any

import yaml

from models import Prechecks

MAX_SPEC_BYTES = 64 * 1024
MAX_TIMEOUT_SECONDS = 10.0
MAX_BODY_BYTES = 1024 * 1024
ORACLE_PREFIX = "oracle:"
PLACEHOLDER = re.compile(r"\$\{([^}]*)\}")
DURATION = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(ms|s|m)?\s*$")
UNIT_SECONDS = {"ms": 0.001, "s": 1.0, "m": 60.0}


class SpecRejected(ValueError):
    pass


def load_spec(text: str) -> dict[str, Any]:
    if len(text.encode()) > MAX_SPEC_BYTES:
        raise SpecRejected("spec is larger than 64 KB")
    try:
        documents = list(yaml.safe_load_all(text))
    except yaml.YAMLError as error:
        raise SpecRejected(f"invalid YAML: {error}") from error
    if len(documents) != 1:
        raise SpecRejected("spec must be exactly one YAML document")
    spec = documents[0]
    if not isinstance(spec, dict):
        raise SpecRejected("spec must be a YAML mapping")
    return spec


def step_names(spec: dict[str, Any]) -> list[str]:
    steps = spec.get("steps")
    if not isinstance(steps, list):
        return []
    return [
        str(step.get("name", "")) if isinstance(step, dict) else "" for step in steps
    ]


def is_oracle_name(name: str) -> bool:
    return name.startswith(ORACLE_PREFIX)


def foreign_placeholders(text: str) -> list[str]:
    return sorted({name for name in PLACEHOLDER.findall(text) if name != "RUN_ID"})


def prechecks(text: str, spec: dict[str, Any] | None) -> Prechecks:
    names = step_names(spec) if spec is not None else []
    return Prechecks(
        has_oracle=any(is_oracle_name(name) for name in names),
        oracle_last=bool(names) and is_oracle_name(names[-1]),
        size_ok=len(text.encode()) <= MAX_SPEC_BYTES,
        placeholders_ok=not foreign_placeholders(text),
    )


def precheck_errors(text: str, checks: Prechecks) -> list[str]:
    errors: list[str] = []
    if not checks.size_ok:
        errors.append("spec is larger than 64 KB")
    if not checks.placeholders_ok:
        names = ", ".join(foreign_placeholders(text))
        errors.append(f"only ${{RUN_ID}} is allowed as a placeholder, found: {names}")
    if not checks.has_oracle:
        errors.append("spec has no step whose name starts with 'oracle:'")
    elif not checks.oracle_last:
        errors.append("the last step must be an oracle step")
    return errors


def clamp_duration(value: Any, limit_seconds: float) -> Any:
    if isinstance(value, bool):
        raise SpecRejected("defaults.timeout must be a number or a duration string")
    if isinstance(value, (int, float)):
        return min(value, limit_seconds)
    if isinstance(value, str):
        match = DURATION.match(value)
        if match is None:
            raise SpecRejected(f"defaults.timeout is not a duration: {value!r}")
        seconds = float(match.group(1)) * UNIT_SECONDS[match.group(2) or "s"]
        return value if seconds <= limit_seconds else f"{int(limit_seconds)}s"
    raise SpecRejected("defaults.timeout must be a number or a duration string")


def rewrite_spec(spec: dict[str, Any]) -> dict[str, Any]:
    rewritten = copy.deepcopy(spec)
    rewritten.pop("target", None)
    rewritten.pop("allowed_hosts", None)
    defaults = rewritten.get("defaults")
    if isinstance(defaults, dict):
        defaults.pop("allowed_hosts", None)
        if "timeout" in defaults:
            defaults["timeout"] = clamp_duration(
                defaults["timeout"], MAX_TIMEOUT_SECONDS
            )
        if "max_body_bytes" in defaults:
            value = defaults["max_body_bytes"]
            if isinstance(value, bool) or not isinstance(value, int):
                raise SpecRejected("defaults.max_body_bytes must be an integer")
            defaults["max_body_bytes"] = min(value, MAX_BODY_BYTES)
    return rewritten


def dump_spec(spec: dict[str, Any]) -> str:
    return yaml.safe_dump(spec, sort_keys=False, allow_unicode=True)
