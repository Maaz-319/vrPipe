import warnings
from hashlib import sha256
from textwrap import dedent

import pytest

from app.rag.chunkers import MarkdownSectionChunker, PythonAstChunker, WholeDocChunker
from app.rag.types import SourceDoc

EMBEDDING_MODEL = "synthetic-embedding-model"


def test_markdown_sections_keep_fenced_text_in_the_example() -> None:
    doc = SourceDoc(
        source_id="playbook/synthetic.md",
        text=dedent("""\
            # Synthetic access policy
            vuln_class: bola

            ## Description
            An order has an owner.

            ### Context
            Ownership is stored with the order.

            ## Attack pattern
            Review the order permission checks.

            ## Oracle pattern
            Return the generic error for a missing order.

            ## Example spec
            ```text
            ## This is sample content
            ```
            """),
        metadata={"source": "synthetic"},
    )

    chunks = MarkdownSectionChunker(EMBEDDING_MODEL).chunk(doc)

    assert [chunk.chunk_id for chunk in chunks] == [
        f"playbook:playbook/synthetic.md:{section}"
        for section in (
            "description",
            "attack_pattern",
            "oracle_pattern",
            "example_spec",
        )
    ]
    assert chunks[0].metadata == {
        "vuln_class": "bola",
        "section": "description",
        "source": "synthetic",
    }
    assert chunks[0].text.startswith("## Description\n")
    assert "### Context" in chunks[0].text
    assert "## This is sample content" in chunks[-1].text
    assert chunks[-1].payload == chunks[-1].text


def test_markdown_requires_the_documented_sections() -> None:
    doc = SourceDoc(
        source_id="playbook/synthetic.md",
        text="# Synthetic\nvuln_class: bola\n\n## Description\nOrder ownership.",
        metadata={},
    )

    with pytest.raises(ValueError, match="invalid playbook section headings"):
        MarkdownSectionChunker(EMBEDDING_MODEL).chunk(doc)


@pytest.mark.parametrize(
    ("preamble", "error"),
    [
        ("# Synthetic\n```text\nvuln_class: bola\n```", "missing vuln_class"),
        ("# Synthetic\n\nvuln_class: bola", "missing vuln_class"),
        ("vuln_class: bola\n# Synthetic", "missing vuln_class"),
        ("# Synthetic\nvuln_class: bola\nvuln_class: other", "ambiguous vuln_class"),
    ],
)
def test_markdown_rejects_missing_or_ambiguous_class_headers(
    preamble: str, error: str
) -> None:
    doc = SourceDoc(
        source_id="playbook/synthetic.md",
        text=(
            f"{preamble}\n\n## Description\nDescription.\n"
            "## Attack pattern\nReview.\n## Oracle pattern\nExpected policy.\n"
            "## Example spec\nExample."
        ),
        metadata={"vuln_class": "bola"},
    )

    with pytest.raises(ValueError, match=error):
        MarkdownSectionChunker(EMBEDDING_MODEL).chunk(doc)


def test_python_ast_chunks_module_definitions_and_direct_methods() -> None:
    doc = SourceDoc(
        source_id="example/orders.py",
        text=dedent('''\
            @route
            async def list_orders():
                """List saved orders."""
                def label():
                    return "order"
                return label()

            class Order:
                @property
                def label(self):
                    return "saved order"
            '''),
        metadata={},
    )
    chunker = PythonAstChunker(
        EMBEDDING_MODEL, {(doc.source_id, "list_orders"): "listOrders"}
    )

    function, cls, method = chunker.chunk(doc)

    assert function.chunk_id == "code:example/orders.py:list_orders"
    assert function.metadata == {
        "file": "example/orders.py",
        "qualname": "list_orders",
        "start_line": 1,
        "end_line": 6,
        "kind": "function",
        "operation_id": "listOrders",
    }
    assert function.payload.startswith("@route\nasync def list_orders():")
    assert (
        function.text
        == f"{doc.source_id}\nlist_orders\nList saved orders.\n{function.payload}"
    )
    assert cls.metadata["kind"] == "class"
    assert method.chunk_id == "code:example/orders.py:Order.label"
    assert method.metadata["kind"] == "method"
    assert method.metadata["start_line"] == 9
    assert method.metadata["operation_id"] is None


def test_python_ast_preserves_unicode_line_separators_in_source() -> None:
    source = 'def greeting():\n    return "hello\u2028world"'
    doc = SourceDoc(source_id="example/greetings.py", text=source, metadata={})

    [chunk] = PythonAstChunker(EMBEDDING_MODEL).chunk(doc)

    assert chunk.payload == source
    assert chunk.text == f"{doc.source_id}\ngreeting\n{source}"
    assert chunk.metadata["end_line"] == 2


@pytest.mark.parametrize(
    ("source_id", "character", "line", "expected_count"),
    [
        ("api_views/users.py", ".", 162, 0),
        ("targets/vampi/api_views/users.py", ".", 162, 0),
        ("example/users.py", ".", 162, 1),
        ("api_views/users.py", ".", 161, 1),
        ("api_views/users.py", "q", 162, 1),
    ],
)
def test_python_ast_suppresses_only_the_known_vampi_warning(
    source_id: str, character: str, line: int, expected_count: int
) -> None:
    source = "\n" * (line - 1) + f'def sample(): return "\\{character}"'
    doc = SourceDoc(source_id=source_id, text=source, metadata={})

    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always", SyntaxWarning)
        [chunk] = PythonAstChunker(EMBEDDING_MODEL).chunk(doc)

    assert chunk.payload == source.lstrip("\n")
    assert [item.category for item in captured] == [SyntaxWarning] * expected_count


def test_python_ast_preserves_the_opening_token_of_a_multiline_decorator() -> None:
    source = '@(\n    decorate\n)\n@other\ndef greeting():\n    return "hello"'
    doc = SourceDoc(source_id="example/greetings.py", text=source, metadata={})

    [chunk] = PythonAstChunker(EMBEDDING_MODEL).chunk(doc)

    assert chunk.payload == source
    assert chunk.metadata["start_line"] == 1
    assert chunk.metadata["end_line"] == 6


def test_python_ast_keeps_distinct_ids_when_definitions_share_a_name() -> None:
    doc = SourceDoc(
        source_id="example/greetings.py",
        text='def greeting():\n    return "hello"\n\ndef greeting():\n    return "hi"\n',
        metadata={},
    )

    chunks = PythonAstChunker(EMBEDDING_MODEL).chunk(doc)

    assert [chunk.chunk_id for chunk in chunks] == [
        "code:example/greetings.py:greeting",
        "code:example/greetings.py:greeting:2",
    ]

    chunker = PythonAstChunker(
        EMBEDDING_MODEL, {(doc.source_id, "greeting"): "getGreeting"}
    )
    with pytest.raises(ValueError, match="ambiguous handler .*getGreeting"):
        chunker.chunk(doc)


def test_python_ast_rejects_one_operation_id_assigned_to_distinct_handlers() -> None:
    with pytest.raises(ValueError, match="ambiguous handler mapping .*getGreeting"):
        PythonAstChunker(
            EMBEDDING_MODEL,
            {
                ("example/greetings.py", "greeting"): "getGreeting",
                ("example/messages.py", "message"): "getGreeting",
            },
        )


def test_whole_doc_keeps_payload_separate_and_hashes_the_embedding_input() -> None:
    doc = SourceDoc(
        source_id="SPEC-001", text="A synthetic summary", metadata={"status": "ready"}
    )
    chunker = WholeDocChunker(
        "saved_specs", EMBEDDING_MODEL, lambda _: "name: Synthetic example"
    )

    [chunk] = chunker.chunk(doc)
    [history_chunk] = WholeDocChunker("history", EMBEDDING_MODEL).chunk(doc)
    [changed_model_chunk] = WholeDocChunker("saved_specs", "another-model").chunk(doc)

    assert chunk.chunk_id == "saved_specs:SPEC-001:document"
    assert chunk.text == doc.text
    assert chunk.payload == "name: Synthetic example"
    assert chunk.metadata == doc.metadata
    assert (
        chunk.content_hash == sha256((doc.text + EMBEDDING_MODEL).encode()).hexdigest()
    )
    assert history_chunk.payload == doc.text
    assert history_chunk.content_hash == chunk.content_hash
    assert changed_model_chunk.content_hash != chunk.content_hash
