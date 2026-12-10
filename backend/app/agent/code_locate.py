import ast
from pathlib import Path

from app.agent.schemas.domain import CodeLocation
from app.agent.schemas.llm import CodeLocationNoRagOut, CodeLocationOut
from app.rag.types import Hit

Definition = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef


def without_unknown_chunks(
    locations: list[CodeLocationOut], candidates: dict[str, Hit]
) -> list[CodeLocation]:
    """Map the model's chunk ids to locations, dropping unknown ids and repeats."""
    mapped: list[CodeLocation] = []
    seen: set[str] = set()
    for location in locations:
        hit = candidates.get(location.chunk_id)
        if hit is None or location.chunk_id in seen:
            continue
        seen.add(location.chunk_id)
        metadata = hit.metadata
        mapped.append(
            CodeLocation(
                file=str(metadata["file"]),
                function=str(metadata["qualname"]),
                start_line=metadata["start_line"],
                end_line=metadata["end_line"],
                role=location.role,
                why=location.why,
                rank=len(mapped) + 1,
            )
        )
    return mapped


def with_ast_lines(
    locations: list[CodeLocationNoRagOut], root: Path, files: set[str]
) -> list[CodeLocation]:
    """Fill line numbers from the AST, only for files we listed and functions that exist."""
    mapped: list[CodeLocation] = []
    seen: set[tuple[str, str]] = set()
    for location in locations:
        key = (location.file, location.function)
        if key in seen:
            continue
        seen.add(key)
        span = (
            function_span(root / location.file, location.function)
            if location.file in files
            else None
        )
        mapped.append(
            CodeLocation(
                file=location.file,
                function=location.function,
                start_line=None if span is None else span[0],
                end_line=None if span is None else span[1],
                role=location.role,
                why=location.why,
                rank=len(mapped) + 1,
            )
        )
    return mapped


def function_span(path: Path, function: str) -> tuple[int, int] | None:
    """The line span of a module function or a `Class.method`, or None when it is not there."""
    try:
        module = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None
    body = module.body
    node: Definition | None = None
    for part in function.split("."):
        node = _find(body, part)
        if node is None:
            return None
        body = node.body
    if node is None or node.end_lineno is None:
        return None
    return node.lineno, node.end_lineno


def _find(body: list[ast.stmt], name: str) -> Definition | None:
    return next(
        (
            child
            for child in body
            if isinstance(child, Definition) and child.name == name
        ),
        None,
    )


def code_files(root: Path) -> list[str]:
    """Every Python file the model may name when the code index is off."""
    if not root.is_dir():
        return []
    return sorted(
        path.relative_to(root).as_posix()
        for path in root.glob("**/*.py")
        if path.is_file()
    )
