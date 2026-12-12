from pathlib import Path

from app.agent.llm import StructuredResult, structured
from app.agent.middleware.injection_guard import wrap_untrusted_report
from app.agent.openapi_index import OPENAPI_FILE
from app.agent.prompt_loader import load_prompt
from app.agent.schemas.llm import BaselineOut
from app.config import settings

NODE = "baseline"


def build_baseline_message(report_md: str, openapi_yaml: str) -> str:
    return (
        f"{wrap_untrusted_report(report_md)}\n\n"
        f"<openapi_spec>\n{openapi_yaml}\n</openapi_spec>"
    )


async def run_baseline(report_md: str) -> StructuredResult[BaselineOut]:
    """The `llm_only` eval target: one large-tier call, report + VAmPI OpenAPI spec → verdict (technical_plan §17.3)."""
    openapi_yaml = (Path(settings.VAMPI_DIR) / OPENAPI_FILE).read_text(encoding="utf-8")
    return await structured(
        "large",
        BaselineOut,
        system=load_prompt(NODE),
        user=build_baseline_message(report_md, openapi_yaml),
        node=NODE,
    )
