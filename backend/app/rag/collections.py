from collections.abc import Callable, Mapping

from app.rag.chunkers import (
    CODE,
    PLAYBOOK,
    MarkdownSectionChunker,
    PythonAstChunker,
    WholeDocChunker,
)
from app.rag.types import CollectionConfig, Loader, SourceDoc

HISTORY = "history"
SAVED_SPECS = "saved_specs"


def collection_configs(
    embedding_model: str,
    *,
    playbook_loader: Loader,
    code_loader: Loader,
    saved_spec_payload: Callable[[SourceDoc], str],
    operation_ids: Mapping[tuple[str, str], str],
) -> dict[str, CollectionConfig]:
    return {
        PLAYBOOK: CollectionConfig(
            name=PLAYBOOK,
            loader=playbook_loader,
            chunker=MarkdownSectionChunker(embedding_model, level=2),
            required_metadata={"vuln_class", "section"},
            k=4,
            min_score=0.30,
            prune_missing=True,
        ),
        CODE: CollectionConfig(
            name=CODE,
            loader=code_loader,
            chunker=PythonAstChunker(embedding_model, operation_ids),
            required_metadata={
                "file",
                "qualname",
                "start_line",
                "end_line",
                "kind",
                "operation_id",
            },
            k=5,
            min_score=0.30,
            prune_missing=True,
        ),
        HISTORY: CollectionConfig(
            name=HISTORY,
            loader=None,
            chunker=WholeDocChunker(HISTORY, embedding_model),
            required_metadata={
                "report_id",
                "source",
                "vuln_class",
                "operation_ids",
                "methods",
                "verdict",
                "status",
            },
            k=5,
            min_score=0.55,
            prune_missing=False,
        ),
        SAVED_SPECS: CollectionConfig(
            name=SAVED_SPECS,
            loader=None,
            chunker=WholeDocChunker(SAVED_SPECS, embedding_model, saved_spec_payload),
            required_metadata={
                "spec_id",
                "report_id",
                "vuln_class",
                "operation_ids",
                "methods",
            },
            k=3,
            min_score=0.55,
            prune_missing=False,
        ),
    }
