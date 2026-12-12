from unittest.mock import create_autospec, patch

import pytest

from app.agent.nodes.dup_check import SpecCandidate, dup_check, run_covered_specs
from app.agent.routing import route_after_dup_check
from app.agent.sandbox import (
    RUNNER_CONFIG_KEY,
    SANDBOX_LOCK,
    SandboxRunner,
    runner_from,
)
from app.agent.schemas.domain import CoveredMatch
from app.agent.schemas.enums import RunStatus, RunTarget
from app.agent.schemas.llm import CandidateJudgementOut
from app.agent.schemas.runner import RunResult, StepResult
from app.agent.verdict import decide
from app.rag.runtime import STORE_CONFIG_KEY
from app.runner_client import FakeRunner, Runner
from tests.unit.test_dup_check import (
    judgement_answer,
    report_state,
    spec_hit,
    store_with,
)

SPEC_YAML = "version: '1'\nid: SEED-001\nname: synthetic coverage fixture\n"


def recorded_result(
    status: RunStatus, *, oracle: bool | None, step_matches: bool = True
) -> RunResult:
    steps = []
    if oracle is not None:
        steps.append(
            StepResult(
                index=1 if step_matches else 2,
                name="synthetic fixture check",
                is_oracle=oracle,
                status="failed",
                failed_assertions=[],
                duration_ms=1,
            )
        )
    return RunResult(
        status=status,
        failed_step=1 if oracle is not None else None,
        failed_step_is_oracle=oracle,
        steps=steps,
        exchanges=[],
        exit_code={"passed": 0, "failed": 1, "error": 2}[status],
        duration_ms=1,
    )


@pytest.mark.parametrize("rag_enabled", [True, False])
async def test_recorded_oracle_failure_is_compatible_with_the_shared_runner_and_routing(
    rag_enabled: bool,
) -> None:
    target: RunTarget = "vulnerable"
    fixture = "Synthetic fixture metadata only"
    inner = create_autospec(Runner, instance=True)

    async def respond(doc: str, target_arg: RunTarget) -> RunResult:
        assert doc == fixture and target_arg == target
        assert SANDBOX_LOCK.locked()
        return recorded_result("failed", oracle=True)

    inner.run.side_effect = respond
    runner = runner_from({"configurable": {RUNNER_CONFIG_KEY: SandboxRunner(inner)}})
    evidence = CoveredMatch.from_recorded_run(
        spec_id="fixture-spec",
        report_id="fixture-report",
        run_ref="fixture-run",
        target=target,
        result=await runner.run(fixture, target),
    )

    inner.run.assert_awaited_once_with(fixture, target)
    assert not SANDBOX_LOCK.locked()
    state = report_state(rag=rag_enabled)
    state["covered_by"] = [evidence]
    assert route_after_dup_check(state) == "decide_verdict"
    verdict = decide(state)
    assert verdict.value == "already_covered"
    assert verdict.evidence_refs == ["covered:fixture-spec"]


@pytest.mark.parametrize(
    ("target", "status", "oracle", "step_matches", "run_ref"),
    [
        ("vulnerable", "passed", None, True, "fixture-run"),
        ("vulnerable", "failed", False, True, "fixture-run"),
        ("vulnerable", "error", None, True, "fixture-run"),
        ("secure", "failed", True, True, "fixture-run"),
        ("vulnerable", "failed", True, False, "fixture-run"),
        ("vulnerable", "failed", True, True, " "),
    ],
)
def test_other_recorded_results_do_not_establish_coverage(
    target: RunTarget,
    status: RunStatus,
    oracle: bool | None,
    step_matches: bool,
    run_ref: str,
) -> None:
    evidence = CoveredMatch.from_recorded_run(
        spec_id="fixture-spec",
        report_id="fixture-report",
        run_ref=run_ref,
        target=target,
        result=recorded_result(status, oracle=oracle, step_matches=step_matches),
    )
    assert not evidence.covered
    state = report_state()
    state["covered_by"] = [evidence]
    assert route_after_dup_check(state) == "reproduction"


async def test_dup_check_runs_a_confirmed_spec_on_vulnerable_vampi() -> None:
    store = store_with(specs=(spec_hit("SEED-001", 0.93, payload=SPEC_YAML),))
    model = judgement_answer(("spec:SEED-001", True))
    inner = create_autospec(Runner, instance=True)

    async def respond(doc: str, target: RunTarget) -> RunResult:
        assert doc == SPEC_YAML and target == "vulnerable"
        assert SANDBOX_LOCK.locked()
        return recorded_result("failed", oracle=True)

    inner.run.side_effect = respond
    events: list[dict] = []
    state = report_state()
    state["dup_check_explain"] = True
    with (
        patch("app.agent.llm.get_model", autospec=True, return_value=model),
        patch(
            "app.agent.events.get_stream_writer",
            autospec=True,
            return_value=events.append,
        ),
    ):
        update = await dup_check(
            state,
            {
                "configurable": {
                    STORE_CONFIG_KEY: store,
                    RUNNER_CONFIG_KEY: SandboxRunner(inner),
                }
            },
        )

    inner.run.assert_awaited_once_with(SPEC_YAML, "vulnerable")
    assert not SANDBOX_LOCK.locked()
    [covered] = update.get("covered_by", [])
    assert (covered.spec_id, covered.report_id, covered.run_ref) == (
        "SEED-001",
        "SEED-001",
        "covered:SEED-001",
    )
    assert covered.covered
    assert update.get("duplicates") == [] and update.get("related") == []
    assert route_after_dup_check(update) == "decide_verdict"
    state.update(update)
    verdict = decide(state)
    assert verdict.value == "already_covered"
    assert verdict.evidence_refs == ["covered:SEED-001"]
    assert [event["kind"] for event in events] == [
        "retrieval",
        "llm_call",
        "tool_call",
        "tool_result",
    ]
    assert events[0]["payload"]["collection"] == "saved_specs"
    assert events[3]["payload"] == {
        "tool": "covered_run",
        "ok": True,
        "summary": "status=failed failed_step=1 oracle=True",
    }


async def test_a_confirmed_spec_that_does_not_fail_its_oracle_is_not_covered() -> None:
    store = store_with(specs=(spec_hit("SEED-001", 0.93, payload=SPEC_YAML),))
    model = judgement_answer(("spec:SEED-001", True))
    runner = create_autospec(Runner, instance=True)
    runner.run.return_value = recorded_result("passed", oracle=None)
    events: list[dict] = []
    with (
        patch("app.agent.llm.get_model", autospec=True, return_value=model),
        patch(
            "app.agent.events.get_stream_writer",
            autospec=True,
            return_value=events.append,
        ),
    ):
        update = await dup_check(
            report_state(),
            {
                "configurable": {
                    STORE_CONFIG_KEY: store,
                    RUNNER_CONFIG_KEY: runner,
                }
            },
        )

    [covered] = update.get("covered_by", [])
    assert not covered.covered
    assert events[-1]["kind"] == "tool_result"
    assert events[-1]["payload"]["ok"] is False
    assert route_after_dup_check(update) == "reproduction"


async def test_rag_off_uses_only_exact_saved_spec_matches() -> None:
    store = store_with(
        specs=(spec_hit("SEED-001", 0.93, operation="listCatalog", payload=SPEC_YAML),)
    )
    state = report_state(rag=False)
    with (
        patch("app.agent.llm.get_model", autospec=True) as get_model,
        patch("app.agent.events.get_stream_writer", autospec=True) as writer,
    ):
        update = await dup_check(
            state,
            {
                "configurable": {
                    STORE_CONFIG_KEY: store,
                    RUNNER_CONFIG_KEY: FakeRunner("accepted"),
                }
            },
        )

    get_model.assert_not_called()
    writer.assert_not_called()
    store.search.assert_not_called()
    assert update.get("covered_by") == []
    assert route_after_dup_check(update) == "reproduction"


async def test_at_most_three_confirmed_specs_run_highest_score_first() -> None:
    offered = {
        f"spec:SEED-00{number}": SpecCandidate(
            spec_id=f"SEED-00{number}",
            hit=spec_hit(
                f"SEED-00{number}",
                number / 10,
                report_id=f"SEED-00{number}",
            ),
            match_kind="semantic",
        )
        for number in range(1, 5)
    }
    judgements = {
        ref: CandidateJudgementOut(
            candidate_ref=ref, same_vulnerability=True, reason="same oracle"
        )
        for ref in offered
    }
    runner = create_autospec(Runner, instance=True)
    runner.run.return_value = recorded_result("failed", oracle=True)

    with patch("app.agent.events.get_stream_writer", autospec=True):
        covered = await run_covered_specs(offered, judgements, runner)

    assert [match.spec_id for match in covered] == [
        "SEED-004",
        "SEED-003",
        "SEED-002",
    ]
    assert runner.run.await_count == 3
