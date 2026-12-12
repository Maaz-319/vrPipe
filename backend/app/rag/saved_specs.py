from typing import Any

from app.rag.runtime import SPEC_YAML_KEY
from app.rag.types import SourceDoc


def saved_spec_doc(
    spec_id: str,
    report_id: str,
    facts_text: str,
    spec_name: str,
    spec_yaml: str,
    operations: dict[str, Any],
) -> SourceDoc:
    """One `saved_specs` document: the originating report's facts text plus the spec name (technical_plan §3.2).

    `operations` holds `vuln_class`, `operation_ids` and `methods`.
    """
    return SourceDoc(
        source_id=spec_id,
        text=f"{facts_text}\nspec: {spec_name}",
        metadata={
            "spec_id": spec_id,
            "report_id": report_id,
            **operations,
            SPEC_YAML_KEY: spec_yaml,
        },
    )
