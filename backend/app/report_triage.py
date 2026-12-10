import argparse
import re
import sys
from collections.abc import Iterator
from pathlib import Path

from app.rag.chunkers import FENCE
from app.services.errors import ServiceError
from app.services.uploads import MAX_UPLOAD_BYTES, validate_upload

SECTION_NAMES = {
    "Summary": {"summary", "description", "overview"},
    "Observed behavior": {"observed behavior", "actual behavior", "observed result"},
    "Expected behavior": {
        "expected behavior",
        "expected result",
        "expected secure behavior",
    },
    "Impact": {"impact", "potential impact", "security impact"},
}
HEADING = re.compile(r" {0,3}#{1,6}[ \t]+(.+)")


def _visible_lines(markdown: str) -> Iterator[str]:
    fence = ""
    inside_comment = False
    for raw_line in markdown.splitlines():
        if fence:
            marker = FENCE.fullmatch(raw_line)
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            continue

        line = ""
        remaining = raw_line
        while remaining:
            if inside_comment:
                _, end, remaining = remaining.partition("-->")
                inside_comment = not end
            else:
                visible, start, remaining = remaining.partition("<!--")
                line += visible
                inside_comment = bool(start)
        marker = FENCE.fullmatch(line)
        if marker:
            fence = marker[1]
        elif not raw_line.startswith(("    ", "\t")):
            yield line


def documented_topics(markdown: str) -> set[str]:
    """Find conventional headings with prose for a maintainer to review."""
    labels = {name: label for label, names in SECTION_NAMES.items() for name in names}
    found: set[str] = set()
    section: str | None = None
    for line in _visible_lines(markdown):
        heading = HEADING.fullmatch(line)
        if heading:
            name = re.sub(r"[ \t]+#+[ \t]*$", "", heading[1]).strip().casefold()
            section = labels.get(name)
        elif section and line.strip():
            found.add(section)
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check one Markdown report for manual review."
    )
    parser.add_argument("report", type=Path)
    report: Path = parser.parse_args(argv).report
    try:
        with report.open("rb") as handle:
            data = handle.read(MAX_UPLOAD_BYTES + 1)
        markdown = validate_upload(report.name, None, data)
    except FileNotFoundError:
        print(
            "Report file not found. Pass the path to an existing .md file.",
            file=sys.stderr,
        )
        return 2
    except OSError:
        print("Could not read the report file.", file=sys.stderr)
        return 2
    except ServiceError as error:
        print(error.detail, file=sys.stderr)
        return 2

    found = documented_topics(markdown)
    print("Maintainer checklist. Confirm the details in the report before acting.")
    for label in SECTION_NAMES:
        hint = "section found" if label in found else "check manually"
        print(f"- {label}: {hint}")
    print("Free-form reports may cover a topic without a heading.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
