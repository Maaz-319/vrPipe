from app.agent.events import emit_llm_call
from app.agent.llm import structured
from app.agent.middleware.injection_guard import (
    flag_patterns,
    wrap_untrusted_report,
)
from app.agent.prompt_loader import load_prompt
from app.agent.schemas.domain import ReportFacts
from app.agent.schemas.llm import ReportFactsOut
from app.agent.state import VrState


class MissingIntakeInput(KeyError):
    """The intake node ran without the report markdown."""


async def intake(state: VrState) -> VrState:
    """Read the untrusted report into structured facts with the small tier (technical_plan §6.1)."""
    report_md = state.get("report_md")
    if report_md is None:
        raise MissingIntakeInput("report_md")
    flag_patterns(report_md, node="intake")
    result = await structured(
        "small",
        ReportFactsOut,
        system=load_prompt("intake"),
        user=build_intake_message(report_md),
        node="intake",
    )
    emit_llm_call("intake", "small", result)
    return {
        "facts": ReportFacts.model_validate(
            {**result.value.model_dump(), "model": result.model}
        )
    }


def build_intake_message(report_md: str) -> str:
    return wrap_untrusted_report(report_md)
