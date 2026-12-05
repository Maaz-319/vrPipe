import ast
import re
import tokenize
import warnings
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from hashlib import sha256
from io import StringIO
from types import MappingProxyType

from pydantic import TypeAdapter

from app.agent.schemas.enums import VulnClass
from app.rag.types import CODE, PLAYBOOK, Chunk, SourceDoc

PLAYBOOK_SECTIONS = {
    "Description": "description",
    "Attack pattern": "attack_pattern",
    "Oracle pattern": "oracle_pattern",
    "Example spec": "example_spec",
}
VULN_CLASS_ADAPTER = TypeAdapter(VulnClass)
VULN_CLASS_HEADER = re.compile(r"vuln_class:[ \t]*(\S+)[ \t]*")
FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")


def _make_chunk(
    doc: SourceDoc,
    collection: str,
    local_key: str,
    text: str,
    payload: str,
    metadata: dict,
    embedding_model: str,
) -> Chunk:
    return Chunk(
        chunk_id=f"{collection}:{doc.source_id}:{local_key}",
        collection=collection,
        text=text,
        payload=payload,
        metadata=doc.metadata | metadata,
        content_hash=sha256((text + embedding_model).encode()).hexdigest(),
    )


@dataclass(frozen=True)
class MarkdownSectionChunker:
    embedding_model: str
    level: int = 2

    def chunk(self, doc: SourceDoc) -> list[Chunk]:
        lines = doc.text.splitlines()
        heading = re.compile(rf" {{0,3}}#{{{self.level}}}[ \t]+(.+)")
        sections: list[tuple[int, str]] = []
        class_declarations: list[int] = []
        fence = ""
        for index, line in enumerate(lines):
            marker = FENCE.fullmatch(line)
            if marker:
                ticks, info = marker.groups()
                if not fence:
                    fence = ticks
                elif ticks.startswith(fence) and not info.strip():
                    fence = ""
                continue
            if fence:
                continue
            if not sections and line.startswith("vuln_class:"):
                class_declarations.append(index)
            match = heading.fullmatch(line)
            if match:
                sections.append((index, match[1].strip()))

        if [title for _, title in sections] != list(PLAYBOOK_SECTIONS):
            raise ValueError(f"{doc.source_id}: invalid playbook section headings")
        if len(class_declarations) > 1:
            raise ValueError(f"{doc.source_id}: ambiguous vuln_class declarations")
        if class_declarations != [1] or not re.fullmatch(r"#[ \t]+\S.*", lines[0]):
            raise ValueError(f"{doc.source_id}: missing vuln_class in playbook header")
        class_line = VULN_CLASS_HEADER.fullmatch(lines[1])
        if class_line is None:
            raise ValueError(f"{doc.source_id}: invalid vuln_class in playbook header")
        vuln_class = VULN_CLASS_ADAPTER.validate_python(class_line[1])

        chunks: list[Chunk] = []
        boundaries = [start for start, _ in sections[1:]] + [len(lines)]
        for (start, title), end in zip(sections, boundaries, strict=True):
            section = PLAYBOOK_SECTIONS[title]
            text = "\n".join(lines[start:end]).rstrip()
            chunks.append(
                _make_chunk(
                    doc,
                    PLAYBOOK,
                    section,
                    text,
                    text,
                    {"vuln_class": vuln_class, "section": section},
                    self.embedding_model,
                )
            )
        return chunks


type Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


def _parse_python(source: str, source_id: str) -> ast.Module:
    if source_id not in {"api_views/users.py", "targets/vampi/api_views/users.py"}:
        return ast.parse(source, filename=source_id)
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=r"^invalid escape sequence '\\\.'$",
            category=SyntaxWarning,
            lineno=162,
        )
        return ast.parse(source, filename=source_id)


def _decorator_lines(source: str) -> dict[int, list[int]]:
    """Find opening decorator tokens by indentation, including parenthesized expressions."""
    lines: dict[int, list[int]] = defaultdict(list)
    at_statement_start = True
    for token in tokenize.generate_tokens(StringIO(source).readline):
        if token.type == tokenize.NEWLINE:
            at_statement_start = True
        elif token.type not in (
            tokenize.NL,
            tokenize.COMMENT,
            tokenize.INDENT,
            tokenize.DEDENT,
        ):
            if at_statement_start and token.type == tokenize.OP and token.string == "@":
                line, column = token.start
                lines[column].append(line)
            at_statement_start = False
    return lines


@dataclass(frozen=True)
class PythonAstChunker:
    """Index Python definitions with optional operation IDs keyed by file and qualified name."""

    embedding_model: str
    operation_ids: Mapping[tuple[str, str], str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        operation_ids = dict(self.operation_ids)
        for operation_id, count in Counter(operation_ids.values()).items():
            if count > 1:
                raise ValueError(
                    f"ambiguous handler mapping for operation {operation_id!r}"
                )
        object.__setattr__(self, "operation_ids", MappingProxyType(operation_ids))

    def chunk(self, doc: SourceDoc) -> list[Chunk]:
        source_text = doc.text.replace("\r\n", "\n").replace("\r", "\n")
        module = _parse_python(source_text, doc.source_id)
        lines = source_text.split("\n")
        decorators = _decorator_lines(source_text)
        definitions: list[tuple[Definition, str, str]] = []
        for node in module.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                definitions.append((node, node.name, "function"))
            elif isinstance(node, ast.ClassDef):
                definitions.append((node, node.name, "class"))
                definitions.extend(
                    (member, f"{node.name}.{member.name}", "method")
                    for member in node.body
                    if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                )

        counts = Counter(qualname for _, qualname, _ in definitions)
        occurrences: Counter[str] = Counter()
        chunks: list[Chunk] = []
        for node, qualname, kind in definitions:
            operation_id = self.operation_ids.get((doc.source_id, qualname))
            if operation_id is not None and counts[qualname] > 1:
                raise ValueError(
                    f"{doc.source_id}: ambiguous handler {qualname!r} for operation {operation_id!r}"
                )
            occurrences[qualname] += 1
            occurrence = occurrences[qualname]
            local_key = qualname if occurrence == 1 else f"{qualname}:{occurrence}"
            start = node.lineno
            if node.decorator_list:
                opening_lines = decorators[node.col_offset]
                first_expression = node.decorator_list[0].lineno
                start = opening_lines[bisect_right(opening_lines, first_expression) - 1]
            end = node.end_lineno
            source = "\n".join(lines[start - 1 : end])
            text = "\n".join(
                part
                for part in (doc.source_id, qualname, ast.get_docstring(node), source)
                if part
            )
            chunks.append(
                _make_chunk(
                    doc,
                    CODE,
                    local_key,
                    text,
                    source,
                    {
                        "file": doc.source_id,
                        "qualname": qualname,
                        "start_line": start,
                        "end_line": end,
                        "kind": kind,
                        "operation_id": operation_id,
                    },
                    self.embedding_model,
                )
            )
        return chunks


@dataclass(frozen=True)
class WholeDocChunker:
    collection: str
    embedding_model: str
    payload_for: Callable[[SourceDoc], str] | None = None

    def chunk(self, doc: SourceDoc) -> list[Chunk]:
        payload = doc.text if self.payload_for is None else self.payload_for(doc)
        return [
            _make_chunk(
                doc,
                self.collection,
                "document",
                doc.text,
                payload,
                {},
                self.embedding_model,
            )
        ]
