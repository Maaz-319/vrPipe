from typing import Literal

from pydantic import BaseModel

ProblemCode = Literal[
    "unauthorized",
    "report_not_found",
    "unsupported_file_type",
    "file_too_large",
    "invalid_encoding",
    "empty_file",
    "validation_error",
    "not_awaiting_review",
    "reason_required",
    "not_failed",
    "github_unavailable",
    "eval_not_found",
    "not_found",
    "method_not_allowed",
    "internal_error",
]

PROBLEM_STATUS: dict[ProblemCode, int] = {
    "unauthorized": 401,
    "report_not_found": 404,
    "unsupported_file_type": 415,
    "file_too_large": 413,
    "invalid_encoding": 422,
    "empty_file": 422,
    "validation_error": 422,
    "not_awaiting_review": 409,
    "reason_required": 422,
    "not_failed": 409,
    "github_unavailable": 502,
    "eval_not_found": 404,
    "not_found": 404,
    "method_not_allowed": 405,
    "internal_error": 500,
}

PROBLEM_TYPE_PREFIX = "https://vrpipe.local/problems/"


class Problem(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    code: ProblemCode
    report_id: str | None = None
