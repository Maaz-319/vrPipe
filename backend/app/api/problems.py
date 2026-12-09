import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.problems import (
    PROBLEM_STATUS,
    PROBLEM_TYPE_PREFIX,
    Problem,
    ProblemCode,
)
from app.services.errors import ServiceError

logger = logging.getLogger(__name__)

PROBLEM_MEDIA_TYPE = "application/problem+json"

PROBLEM_TITLE: dict[ProblemCode, str] = {
    "unauthorized": "Unauthorized",
    "report_not_found": "Report not found",
    "unsupported_file_type": "Unsupported file type",
    "file_too_large": "File too large",
    "invalid_encoding": "Invalid encoding",
    "empty_file": "Empty file",
    "validation_error": "Validation error",
    "not_awaiting_review": "Report is not awaiting review",
    "reason_required": "Reason required",
    "not_failed": "Report has not failed",
    "github_unavailable": "GitHub unavailable",
    "eval_not_found": "Eval results not found",
    "not_found": "Not found",
    "method_not_allowed": "Method not allowed",
    "internal_error": "Internal error",
}


def problem_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses` entries documenting problem+json bodies for these statuses."""
    return {
        status: {"model": Problem, "content": {PROBLEM_MEDIA_TYPE: {}}}
        for status in statuses
    }


PROBLEM_RESPONSES = problem_responses(401, 404, 422)


class ProblemError(Exception):
    """An error the API returns as application/problem+json with a §10.1 code."""

    def __init__(
        self,
        code: ProblemCode,
        detail: str,
        report_id: str | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(detail)
        self.code: ProblemCode = code
        self.detail = detail
        self.report_id = report_id
        self.headers = headers


def problem_response(
    code: ProblemCode,
    detail: str,
    report_id: str | None = None,
    headers: dict[str, str] | None = None,
    status: int | None = None,
) -> JSONResponse:
    """Build a problem+json response. status overrides the code's default."""
    problem = Problem(
        type=PROBLEM_TYPE_PREFIX + code,
        title=PROBLEM_TITLE[code],
        status=status or PROBLEM_STATUS[code],
        detail=detail,
        code=code,
        report_id=report_id,
    )
    return JSONResponse(
        problem.model_dump(exclude_none=True),
        status_code=problem.status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


def _format_validation_errors(exc: RequestValidationError) -> str:
    parts = []
    for error in exc.errors():
        location = ".".join(str(item) for item in error.get("loc", ()))
        parts.append(f"{location}: {error.get('msg', 'invalid')}")
    return "; ".join(parts)


async def _handle_problem(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ProblemError)
    return problem_response(exc.code, exc.detail, exc.report_id, exc.headers)


async def _handle_service(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ServiceError)
    return problem_response(exc.code, exc.detail, exc.report_id)


async def _handle_validation(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    return problem_response("validation_error", _format_validation_errors(exc))


async def _handle_http(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    if exc.status_code == 405:
        return problem_response("method_not_allowed", "Method not allowed on this path")
    if exc.status_code == 404:
        return problem_response("not_found", "No such path")
    return problem_response(
        "internal_error",
        str(exc.detail),
        status=exc.status_code,
        headers=dict(exc.headers) if exc.headers else None,
    )


async def _handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error", exc_info=exc)
    return problem_response("internal_error", "Unexpected server error")


def register_problem_handlers(app: FastAPI) -> None:
    """Make every error response application/problem+json."""
    app.add_exception_handler(ProblemError, _handle_problem)
    app.add_exception_handler(ServiceError, _handle_service)
    app.add_exception_handler(RequestValidationError, _handle_validation)
    app.add_exception_handler(StarletteHTTPException, _handle_http)
    app.add_exception_handler(Exception, _handle_unexpected)
