from app.schemas.problems import ProblemCode


class ServiceError(Exception):
    """A business rule refused the request. The API returns it as problem+json with this §10.1 code."""

    def __init__(
        self, code: ProblemCode, detail: str, report_id: str | None = None
    ) -> None:
        super().__init__(detail)
        self.code: ProblemCode = code
        self.detail = detail
        self.report_id = report_id
