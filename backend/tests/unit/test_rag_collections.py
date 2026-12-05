from collections.abc import Iterable

import pytest

from app.rag.chunkers import MarkdownSectionChunker, PythonAstChunker, WholeDocChunker
from app.rag.collections import collection_configs
from app.rag.types import CollectionConfig, SourceDoc


class EmptyLoader:
    def load(self) -> Iterable[SourceDoc]:
        return ()


@pytest.fixture
def configs() -> dict[str, CollectionConfig]:
    return collection_configs(
        "synthetic-model",
        playbook_loader=EmptyLoader(),
        code_loader=EmptyLoader(),
        saved_spec_payload=lambda _: "name: Synthetic example",
        operation_ids={},
    )


def test_playbook_collection(configs: dict[str, CollectionConfig]) -> None:
    config = configs["playbook"]

    assert config.name == "playbook"
    assert isinstance(config.loader, EmptyLoader)
    assert isinstance(config.chunker, MarkdownSectionChunker)
    assert config.chunker.level == 2
    assert config.required_metadata == {"vuln_class", "section"}
    assert (config.k, config.min_score, config.prune_missing) == (4, 0.30, True)


def test_code_collection(configs: dict[str, CollectionConfig]) -> None:
    config = configs["code"]

    assert config.name == "code"
    assert isinstance(config.loader, EmptyLoader)
    assert isinstance(config.chunker, PythonAstChunker)
    assert config.required_metadata == {
        "file",
        "qualname",
        "start_line",
        "end_line",
        "kind",
        "operation_id",
    }
    assert (config.k, config.min_score, config.prune_missing) == (5, 0.30, True)


def test_history_collection(configs: dict[str, CollectionConfig]) -> None:
    config = configs["history"]
    doc = SourceDoc(source_id="REPORT-001", text="Synthetic facts", metadata={})

    assert config.name == "history"
    assert config.loader is None
    assert isinstance(config.chunker, WholeDocChunker)
    assert config.required_metadata == {
        "report_id",
        "source",
        "vuln_class",
        "operation_ids",
        "methods",
        "verdict",
        "status",
    }
    assert (config.k, config.min_score, config.prune_missing) == (5, 0.55, False)
    [chunk] = config.chunker.chunk(doc)
    assert (chunk.collection, chunk.text, chunk.payload) == (
        "history",
        doc.text,
        doc.text,
    )


def test_saved_specs_collection(configs: dict[str, CollectionConfig]) -> None:
    config = configs["saved_specs"]
    doc = SourceDoc(
        source_id="SPEC-001", text="Synthetic facts\nSynthetic example", metadata={}
    )

    assert config.name == "saved_specs"
    assert config.loader is None
    assert isinstance(config.chunker, WholeDocChunker)
    assert config.required_metadata == {
        "spec_id",
        "report_id",
        "vuln_class",
        "operation_ids",
        "methods",
    }
    assert (config.k, config.min_score, config.prune_missing) == (3, 0.55, False)
    [chunk] = config.chunker.chunk(doc)
    assert (chunk.collection, chunk.text, chunk.payload) == (
        "saved_specs",
        doc.text,
        "name: Synthetic example",
    )
