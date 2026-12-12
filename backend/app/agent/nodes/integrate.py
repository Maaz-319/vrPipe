import re

import yaml
from langchain_core.runnables import RunnableConfig

from app.agent.github_runtime import github_from
from app.agent.routing import MissingStateError
from app.agent.saved_specs import save_approved_spec, with_spec_id
from app.agent.stages import emit_event, emit_status
from app.agent.state import VrState
from app.agent.verdict import attempt_by_no
from app.services.github import pr_body, pr_title

CI_BASE_URL = "${EXPLOITSPEC_BASE_URL:-http://127.0.0.1:5000}"
RUN_ID_PATTERN = re.compile(r"\$\{RUN_ID\}")
CI_RUN_ID = "${RUN_ID:-ci}"


def integrate_spec(spec_yaml: str, report_id: str) -> tuple[str, str]:
    """Rewrite the final attempt's spec for the fork's CI (technical_plan §6.10 steps 2-3) and return it with its `name`."""
    with_id, name = with_spec_id(spec_yaml, report_id)
    spec = yaml.safe_load(with_id)
    spec["target"] = {"base_url": CI_BASE_URL}
    text = yaml.safe_dump(spec, sort_keys=False, allow_unicode=True)
    return RUN_ID_PATTERN.sub(lambda _: CI_RUN_ID, text), name


async def integrate(state: VrState, config: RunnableConfig) -> VrState:
    """Save the approved spec, then open its PR in the VAmPI fork. Safe to re-run (technical_plan §6.10)."""
    await save_approved_spec(state, config)
    report_id = state.get("report_id")
    verdict = state.get("verdict")
    repro = state.get("repro")
    summary = state.get("summary")
    if report_id is None:
        raise MissingStateError("report_id")
    if verdict is None:
        raise MissingStateError("verdict")
    if repro is None:
        raise MissingStateError("repro")
    if summary is None:
        raise MissingStateError("summary")
    attempt = attempt_by_no(state.get("attempts", []), repro.final_attempt_no)
    if attempt is None:
        raise MissingStateError(f"attempt {repro.final_attempt_no}")
    spec_yaml, spec_name = integrate_spec(attempt.yaml, report_id)
    pr = await github_from(config).open_pull_request(
        report_id,
        spec_yaml,
        pr_title(report_id, spec_name, verdict),
        pr_body(
            report_id,
            verdict,
            summary,
            state.get("cvss"),
            state.get("code_locations", []),
            attempt,
        ),
    )
    emit_event("pr_opened", "integrate", {"url": pr.url, "number": pr.number})
    emit_status("integrate", "approved_pr_opened")
    return {"pr": pr}
