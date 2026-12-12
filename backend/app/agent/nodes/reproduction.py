import json
from pathlib import Path
from typing import Any

import httpx
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    ModelCallLimitMiddleware,
    ModelRetryMiddleware,
    PIIMiddleware,
    ToolCallLimitMiddleware,
    ToolCallRequest,
    ToolErrorMiddleware,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

from app.agent.llm import (
    RETRY_INITIAL_DELAY_SECONDS,
    RETRY_MAX_DELAY_SECONDS,
    get_model,
    is_retryable_model_error,
)
from app.agent.middleware.audit import AuditMiddleware
from app.agent.middleware.injection_guard import (
    InjectionGuardMiddleware,
    wrap_untrusted_report,
)
from app.agent.openapi_index import OpenApiOperation, load_operations
from app.agent.prompt_loader import load_prompt
from app.agent.sandbox import runner_from
from app.agent.schemas.domain import ReportFacts, Screening
from app.agent.state import VrState
from app.agent.tools.exploitspec import (
    ClaimChecker,
    ReproductionSession,
    RunnerUnavailable,
    build_tools,
    compute_repro_outcome,
    run_claim_check,
)
from app.config import settings
from app.runner_client import Runner


class MissingReproductionInput(KeyError):
    """The reproduction node ran before facts or screening were written."""


async def reproduction(state: VrState, config: RunnableConfig) -> VrState:
    """Run the reproduction agent against the runner from the graph config."""
    return await run_reproduction(state, runner_from(config))


async def run_reproduction(
    state: VrState,
    runner: Runner,
    *,
    model: BaseChatModel | None = None,
    claim_checker: ClaimChecker | None = None,
    operations: list[OpenApiOperation] | None = None,
) -> VrState:
    """Build the agent, run it, and compute the outcome from the recorded attempts."""
    facts = state.get("facts")
    screening = state.get("screening")
    if facts is None or screening is None:
        raise MissingReproductionInput("facts" if facts is None else "screening")
    available = operations if operations is not None else vampi_operations()
    session = ReproductionSession(
        runner,
        facts,
        screening,
        operations=available,
        claim_checker=claim_checker or run_claim_check,
    )
    agent = create_agent(
        model or get_model("large"),
        build_tools(session, rag_enabled=state.get("rag_enabled", False)),
        system_prompt=load_prompt("reproduction"),
        middleware=_middleware(),
    )
    await agent.ainvoke(
        {
            "messages": [
                HumanMessage(
                    content=build_message(
                        facts, screening, state.get("report_md", ""), available
                    )
                )
            ]
        }
    )
    return {
        "attempts": session.attempts,
        "repro": compute_repro_outcome(session.attempts),
    }


def vampi_operations() -> list[OpenApiOperation]:
    return load_operations(Path(settings.VAMPI_DIR) / "openapi_specs" / "openapi3.yml")


def build_message(
    facts: ReportFacts,
    screening: Screening,
    report_md: str,
    operations: list[OpenApiOperation],
) -> str:
    operation_ids = [operation.operation_id for operation in operations]
    return (
        f"<report_facts>{facts.model_dump_json()}</report_facts>\n"
        f"<screening>{screening.model_dump_json()}</screening>\n"
        f"<operations>{json.dumps(operation_ids)}</operations>\n"
        f"{wrap_untrusted_report(report_md)}"
    )


def _middleware() -> list[AgentMiddleware[Any, Any, Any]]:
    return [
        ModelCallLimitMiddleware(
            run_limit=settings.MAX_AGENT_MODEL_CALLS, exit_behavior="end"
        ),
        ToolCallLimitMiddleware(
            tool_name="calibrate_spec",
            run_limit=settings.MAX_SPEC_ATTEMPTS,
            exit_behavior="continue",
        ),
        ToolCallLimitMiddleware(
            tool_name="validate_spec",
            run_limit=settings.MAX_VALIDATE_CALLS,
            exit_behavior="continue",
        ),
        ModelRetryMiddleware(
            max_retries=settings.LLM_MAX_RETRIES,
            retry_on=is_retryable_model_error,
            on_failure="error",
            initial_delay=RETRY_INITIAL_DELAY_SECONDS,
            max_delay=RETRY_MAX_DELAY_SECONDS,
            jitter=True,
        ),
        ToolErrorMiddleware(on_error=_tool_error),
        PIIMiddleware("email", strategy="redact"),
        AuditMiddleware(node="reproduction", tier="large"),
        InjectionGuardMiddleware(node="reproduction"),
    ]


def _tool_error(error: Exception, request: ToolCallRequest) -> str | None:
    if isinstance(error, (RunnerUnavailable, httpx.HTTPError)):
        return None
    name = request.tool_call["name"]
    return f"{name} failed with {type(error).__name__}. Fix the input and try again."
