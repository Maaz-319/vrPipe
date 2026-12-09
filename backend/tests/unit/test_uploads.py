import pytest

from app.schemas.problems import ProblemCode
from app.services.errors import ServiceError
from app.services.uploads import MAX_UPLOAD_BYTES, validate_upload

REPORT = b"# BOLA on /books\n\nAny user can read any book.\n"


@pytest.mark.parametrize(
    ("filename", "content_type"),
    [
        ("report.md", "text/markdown"),
        ("REPORT.MD", "text/plain; charset=utf-8"),
        ("report.md", "application/octet-stream"),
        ("report.md", None),
    ],
)
def test_accepts_markdown(filename: str, content_type: str | None) -> None:
    assert validate_upload(filename, content_type, REPORT).startswith("# BOLA")


def test_strips_utf8_bom() -> None:
    assert validate_upload("r.md", "text/markdown", b"\xef\xbb\xbf# Title") == "# Title"


@pytest.mark.parametrize(
    ("filename", "content_type", "data", "code"),
    [
        ("report.txt", "text/plain", REPORT, "unsupported_file_type"),
        ("report", "text/markdown", REPORT, "unsupported_file_type"),
        (None, "text/markdown", REPORT, "unsupported_file_type"),
        ("report.md", "application/pdf", REPORT, "unsupported_file_type"),
        ("report.md", "text/markdown", b"a" * (MAX_UPLOAD_BYTES + 1), "file_too_large"),
        ("report.md", "text/markdown", b"\xff\xfe bad", "invalid_encoding"),
        ("report.md", "text/markdown", b"", "empty_file"),
        ("report.md", "text/markdown", b" \n\t \n", "empty_file"),
    ],
)
def test_rejects(
    filename: str | None, content_type: str, data: bytes, code: ProblemCode
) -> None:
    with pytest.raises(ServiceError) as caught:
        validate_upload(filename, content_type, data)
    assert caught.value.code == code


def test_exactly_max_size_is_allowed() -> None:
    assert validate_upload("r.md", "text/markdown", b"a" * MAX_UPLOAD_BYTES)
