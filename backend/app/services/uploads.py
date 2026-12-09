from pathlib import PurePath

from app.services.errors import ServiceError

MAX_UPLOAD_BYTES = 100 * 1024
ALLOWED_CONTENT_TYPES = frozenset(
    {"text/markdown", "text/plain", "application/octet-stream", ""}
)


def validate_upload(filename: str | None, content_type: str | None, data: bytes) -> str:
    """Check an uploaded report (FR-1, technical_plan §10.1) and return its text.

    `data` may be cut at MAX_UPLOAD_BYTES + 1, which is enough to tell it's too large.
    """
    media_type = (content_type or "").split(";")[0].strip().lower()
    if (
        PurePath(filename or "").suffix.lower() != ".md"
        or media_type not in ALLOWED_CONTENT_TYPES
    ):
        raise ServiceError(
            "unsupported_file_type", "Only .md files (text/markdown) are accepted"
        )
    if len(data) > MAX_UPLOAD_BYTES:
        raise ServiceError("file_too_large", "The file is larger than 100 KB")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ServiceError("invalid_encoding", "The file is not valid UTF-8") from exc
    if not text.strip():
        raise ServiceError("empty_file", "The file is empty")
    return text
