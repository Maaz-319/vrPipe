from pathlib import Path

import pytest

from app.report_triage import documented_topics, main


def test_complete_report_finds_all_four_topics(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report = tmp_path / "sample catalog.md"
    report.write_text(
        "# Catalog label\n\n"
        "## Summary\nA shelf label is outdated.\n\n"
        "## Observed behavior\nThe old label appears.\n\n"
        "## Expected behavior\nThe current label appears.\n\n"
        "## Impact\nReaders may misunderstand the label.\n",
        encoding="utf-8",
    )

    assert main([str(report)]) == 0
    output = capsys.readouterr()
    assert output.out.splitlines()[1:5] == [
        "- Summary: section found",
        "- Observed behavior: section found",
        "- Expected behavior: section found",
        "- Impact: section found",
    ]
    assert "A shelf label is outdated" not in output.out
    assert output.err == ""


def test_manual_checklist_uses_visible_sections_with_content() -> None:
    report = """# Sample catalog report

## Summary ##
The sorting label is confusing.

## Actual behavior
The heading reads Oldest first.

## Expected result

<!-- Details forthcoming. -->

~~~text
## Expected behavior
Example text.
~~~

<!--
## Impact
Hidden text.
-->
"""

    assert documented_topics(report) == {"Summary", "Observed behavior"}


def test_free_form_report_returns_neutral_hints_without_echoing_content(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report = tmp_path / "sample.md"
    report.write_text("# Sample catalog report\n\nThe shelf label needs review.\n")

    assert main([str(report)]) == 0
    output = capsys.readouterr()
    assert output.out.count("check manually") == 4
    assert "The shelf label" not in output.out
    assert output.err == ""


def test_manual_checklist_reuses_report_upload_validation(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    report = tmp_path / "sample.txt"
    report.write_text("Example invalid file type.")

    assert main([str(report)]) == 2
    assert "Only .md files" in capsys.readouterr().err


def test_missing_report_explains_that_the_path_must_exist(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(tmp_path / "missing.md")]) == 2
    assert "Pass the path to an existing .md file" in capsys.readouterr().err


def test_unreadable_report_returns_a_clear_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    directory = tmp_path / "directory.md"
    directory.mkdir()

    assert main([str(directory)]) == 2
    assert capsys.readouterr().err == "Could not read the report file.\n"
