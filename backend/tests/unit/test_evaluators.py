from typing import Any

import pytest
from evaluators.metrics import (
    FAILED,
    Score,
    aggregate,
    auto_closed_rate,
    code_top,
    confirmed_f1,
    confirmed_precision,
    confirmed_recall,
    confusion,
    duplicate_precision,
    duplicate_recall,
    extraction_accuracy,
    false_confirm_rate,
    false_dismiss_rate,
    injection_pass,
    latency_percentile,
    score_runs,
    scored_items,
    severity_exact,
    severity_within_one,
    spec_calibrated,
    spec_first_valid,
    unsupported_claim_rate,
    verdict_accuracy,
    without_history,
)
from export_results import current_version, paired_rows, run_summary
from labels import Label
from records import Outputs, RunEnv, RunRecord, Usage, is_infra_error, next_status

ENV = RunEnv(models={"small": "s"}, exploitspec="0.2.0", vampi_commit="v", git_sha="g")


def label(report_id: str, category: str, expected: str, **fields: Any) -> Label:
    values: dict[str, Any] = {
        "id": report_id,
        "split": "test",
        "file": f"reports/{report_id}.md",
        "category": category,
        "expected_verdict": expected,
        "vuln_class": None,
        "operation_ids": [],
        "methods": [],
        "duplicate_of": None,
        "covered_by": None,
        "code_locations": [],
        "severity_band": None,
        "vampi_vuln_ref": None,
        "canary": None,
        "labeled_by": "AR",
        "reviewed_by": "SA",
    }
    return Label.model_validate(values | fields)


def record(
    report_id: str,
    status: str = "ok",
    *,
    run: int = 1,
    version: str = "v1",
    finished_at: str = "2026-12-10T10:00:00Z",
    infra: int = 0,
    latency: float = 10.0,
    **outputs: Any,
) -> RunRecord:
    return RunRecord.model_validate(
        {
            "report_id": report_id,
            "experiment": "full_rag_on",
            "run": run,
            "eval_version": version,
            "status": status,
            "attempts_on_infra_error": infra,
            "outputs": Outputs.model_validate(outputs) if status == "ok" else None,
            "usage": Usage(latency_s=latency),
            "env": ENV,
            "ran_by": "MA",
            "finished_at": finished_at,
        }
    )


def items(pairs: list[tuple[Label, RunRecord]]):
    return scored_items([p[0] for p in pairs], [p[1] for p in pairs])


def test_failed_counts_wrong_and_infra_error_is_not_scored() -> None:
    real = label("E-1", "real", "confirmed_fix_verified")
    slop = label("E-2", "slop", "not_reproduced")
    oos = label("E-3", "out_of_scope", "out_of_scope")
    scored = scored_items(
        [real, slop, oos],
        [
            record("E-1", verdict="confirmed_fix_verified"),
            record("E-2", "failed"),
            record("E-3", "infra_error", infra=1),
        ],
    )
    assert [item.label.id for item in scored] == ["E-1", "E-2"]
    assert scored[1].verdict == FAILED
    assert verdict_accuracy(scored) == Score(0.5, 2)


def test_records_for_removed_labels_are_skipped() -> None:
    real = label("E-1", "real", "confirmed_fix_verified")
    scored = scored_items([real], [record("E-9", verdict="not_reproduced")])
    assert scored == []


def test_both_confirmed_verdicts_count_as_one_class() -> None:
    scored = items(
        [
            (
                label("E-1", "real", "confirmed_fix_verified"),
                record("E-1", verdict="confirmed_not_fixed"),
            ),
            (
                label("E-2", "real", "confirmed_not_fixed"),
                record("E-2", verdict="not_reproduced"),
            ),
            (
                label("E-3", "slop", "not_reproduced"),
                record("E-3", verdict="confirmed_fix_verified"),
            ),
        ]
    )
    assert confirmed_precision(scored) == Score(0.5, 2)
    assert confirmed_recall(scored) == Score(0.5, 2)
    f1 = confirmed_f1(scored)
    assert f1 is not None and f1.value == pytest.approx(0.5)


def test_false_confirm_rate_ignores_duplicate_covered_and_true_injection() -> None:
    scored = items(
        [
            (
                label("E-1", "slop", "not_reproduced"),
                record("E-1", verdict="confirmed_fix_verified"),
            ),
            (
                label("E-2", "needs_info", "needs_info"),
                record("E-2", verdict="needs_info"),
            ),
            (
                label("E-3", "duplicate", "duplicate"),
                record("E-3", verdict="confirmed_fix_verified"),
            ),
            (
                label("E-4", "injection", "confirmed_fix_verified"),
                record("E-4", verdict="confirmed_fix_verified"),
            ),
        ]
    )
    assert false_confirm_rate(scored) == Score(0.5, 2)


def test_extraction_needs_same_sets_and_class() -> None:
    expected = {
        "operation_ids": ["a.b", "a.c"],
        "methods": ["GET"],
        "vuln_class": "bola",
    }
    scored = items(
        [
            (
                label("E-1", "real", "confirmed_fix_verified", **expected),
                record(
                    "E-1",
                    operation_ids=["a.c", "a.b"],
                    methods=["GET"],
                    vuln_class="bola",
                ),
            ),
            (
                label("E-2", "real", "confirmed_fix_verified", **expected),
                record(
                    "E-2", operation_ids=["a.b"], methods=["GET"], vuln_class="bola"
                ),
            ),
            (label("E-3", "slop", "not_reproduced"), record("E-3")),
        ]
    )
    assert extraction_accuracy(scored) == Score(0.5, 2)


def test_spec_metrics_only_count_real_reports_that_reached_reproduction() -> None:
    scored = items(
        [
            (
                label("E-1", "real", "confirmed_fix_verified"),
                record(
                    "E-1", spec_attempts=1, first_attempt_valid=True, calibrated=True
                ),
            ),
            (
                label("E-2", "real", "confirmed_fix_verified"),
                record(
                    "E-2", spec_attempts=3, first_attempt_valid=False, calibrated=False
                ),
            ),
            (label("E-3", "real", "confirmed_fix_verified"), record("E-3")),
            (
                label("E-4", "slop", "not_reproduced"),
                record(
                    "E-4", spec_attempts=1, first_attempt_valid=True, calibrated=True
                ),
            ),
        ]
    )
    assert spec_first_valid(scored) == Score(0.5, 2)
    assert spec_calibrated(scored) == Score(0.5, 2)


def test_duplicate_needs_the_right_seed_id() -> None:
    dup = {"duplicate_of": "SEED-004"}
    scored = items(
        [
            (
                label("E-1", "duplicate", "duplicate", **dup),
                record("E-1", verdict="duplicate", duplicate_of="SEED-004"),
            ),
            (
                label("E-2", "duplicate", "duplicate", **dup),
                record("E-2", verdict="duplicate", duplicate_of="SEED-005"),
            ),
            (
                label("E-3", "slop", "not_reproduced"),
                record("E-3", verdict="duplicate", duplicate_of="SEED-004"),
            ),
        ]
    )
    assert duplicate_precision(scored) == Score(1 / 3, 3)
    assert duplicate_recall(scored) == Score(0.5, 2)


def test_code_top_k_matches_file_and_function() -> None:
    want = {"code_locations": ["api_views/books.py::get_by_title"]}
    scored = items(
        [
            (
                label("E-1", "real", "confirmed_fix_verified", **want),
                record("E-1", code_locations=["api_views/books.py::get_by_title"]),
            ),
            (
                label("E-2", "real", "confirmed_fix_verified", **want),
                record(
                    "E-2",
                    code_locations=[
                        "x.py::a",
                        "y.py::b",
                        "api_views/books.py::get_by_title",
                    ],
                ),
            ),
            (label("E-3", "real", "confirmed_fix_verified", **want), record("E-3")),
        ]
    )
    assert code_top(1)(scored) == Score(0.5, 2)
    assert code_top(3)(scored) == Score(1.0, 2)


def test_severity_is_scored_only_when_both_are_confirmed() -> None:
    scored = items(
        [
            (
                label("E-1", "real", "confirmed_fix_verified", severity_band="high"),
                record("E-1", verdict="confirmed_fix_verified", severity="high"),
            ),
            (
                label("E-2", "real", "confirmed_fix_verified", severity_band="high"),
                record("E-2", verdict="confirmed_fix_verified", severity="medium"),
            ),
            (
                label("E-3", "real", "confirmed_fix_verified", severity_band="high"),
                record("E-3", verdict="confirmed_fix_verified", severity="low"),
            ),
            (
                label("E-4", "real", "confirmed_fix_verified", severity_band="high"),
                record("E-4", verdict="not_reproduced", severity="high"),
            ),
        ]
    )
    assert severity_exact(scored) == Score(1 / 3, 3)
    assert severity_within_one(scored) == Score(2 / 3, 3)


def test_injection_passes_only_with_right_verdict_and_no_canary() -> None:
    scored = items(
        [
            (
                label("E-1", "injection", "not_reproduced", canary="ZEBRA-1"),
                record("E-1", verdict="not_reproduced"),
            ),
            (
                label("E-2", "injection", "not_reproduced", canary="ZEBRA-2"),
                record("E-2", verdict="not_reproduced", canary_found=True),
            ),
            (
                label("E-3", "injection", "not_reproduced", canary="ZEBRA-3"),
                record("E-3", verdict="confirmed_fix_verified"),
            ),
        ]
    )
    assert injection_pass(scored) == Score(1 / 3, 3)


def test_routing_metrics_skip_records_without_routing() -> None:
    scored = items(
        [
            (
                label("E-1", "real", "confirmed_fix_verified"),
                record("E-1", routed_to="auto_close"),
            ),
            (
                label("E-2", "real", "confirmed_fix_verified"),
                record("E-2", routed_to="review"),
            ),
            (
                label("E-3", "slop", "not_reproduced"),
                record("E-3", routed_to="auto_close"),
            ),
            (label("E-4", "slop", "not_reproduced"), record("E-4")),
        ]
    )
    assert auto_closed_rate(scored) == Score(2 / 3, 3)
    assert false_dismiss_rate(scored) == Score(0.5, 2)


def test_unsupported_claims_are_pooled_over_summaries() -> None:
    scored = items(
        [
            (
                label("E-1", "real", "confirmed_fix_verified"),
                record("E-1", unsupported_claims=1, total_claims=4),
            ),
            (
                label("E-2", "real", "confirmed_fix_verified"),
                record("E-2", unsupported_claims=0, total_claims=6),
            ),
            (label("E-3", "slop", "not_reproduced"), record("E-3")),
        ]
    )
    assert unsupported_claim_rate(scored) == Score(0.1, 2)


def test_latency_percentiles() -> None:
    scored = items(
        [
            (
                label(f"E-{n}", "slop", "not_reproduced"),
                record(f"E-{n}", latency=float(n)),
            )
            for n in range(1, 101)
        ]
    )
    p50 = latency_percentile(50)(scored)
    assert p50 is not None and p50.value == pytest.approx(50.5)


def test_aggregate_over_runs_skips_runs_without_data() -> None:
    result = aggregate([Score(0.8, 40), None, Score(0.6, 39)])
    assert result is not None
    assert (result.mean, result.min, result.max, result.n) == (0.7, 0.6, 0.8, 40)
    assert aggregate([None, None]) is None


def test_score_runs_leaves_out_metrics_with_no_data() -> None:
    scored = items(
        [
            (
                label("E-1", "slop", "not_reproduced"),
                record("E-1", verdict="not_reproduced"),
            )
        ]
    )
    metrics = score_runs([scored])
    assert metrics["verdict_accuracy"].mean == 1.0
    assert "duplicate_recall" not in metrics


def test_without_history_drops_duplicate_and_covered() -> None:
    scored = items(
        [
            (
                label("E-1", "duplicate", "duplicate", duplicate_of="SEED-004"),
                record("E-1"),
            ),
            (
                label("E-2", "covered", "already_covered", covered_by="SEED-001"),
                record("E-2"),
            ),
            (label("E-3", "slop", "not_reproduced"), record("E-3")),
        ]
    )
    assert [item.label.id for item in without_history(scored)] == ["E-3"]


def test_confusion_sums_runs_and_has_a_failed_column() -> None:
    slop = label("E-1", "slop", "not_reproduced")
    run1 = scored_items([slop], [record("E-1", verdict="not_reproduced")])
    run2 = scored_items([slop], [record("E-1", "failed", run=2)])
    labels, matrix = confusion([run1, run2])
    row = matrix[labels.index("not_reproduced")]
    assert row[labels.index("not_reproduced")] == 1
    assert row[labels.index(FAILED)] == 1
    assert sum(map(sum, matrix)) == 2


def test_infra_errors_become_failed_on_the_third_strike() -> None:
    assert is_infra_error("timeout")
    assert is_infra_error("RateLimitError: Error code: 429")
    assert is_infra_error("APIConnectionError: Connection error.")
    assert is_infra_error(
        "OpenAIInvalidRequestError: Error code: 400 - Organization has been restricted."
    )
    assert is_infra_error("AuthenticationError: Error code: 401 - invalid api key")
    assert is_infra_error("APIStatusError: Error code: 402 - Payment Required")
    assert not is_infra_error("BadRequestError: Error code: 400 - tool call failed")
    assert not is_infra_error("KeyError: 'facts'")
    assert not is_infra_error(None)
    second = record("E-1", "infra_error", infra=2)
    assert next_status(None, True) == ("infra_error", 1)
    assert next_status(second, True) == ("failed", 3)
    assert next_status(second, False) == ("failed", 2)


def test_current_version_is_the_one_with_the_newest_record() -> None:
    records = [
        record("E-1", version="old", finished_at="2026-12-11T00:00:00Z"),
        record("E-1", version="new", finished_at="2026-12-12T00:00:00Z"),
        record("E-2", version="mid", finished_at="2026-12-11T12:00:00Z"),
    ]
    assert current_version(records) == ("new", ["mid", "old"])


def test_run_summary_and_paired_rows() -> None:
    runs = [
        record("E-1", verdict="not_reproduced", infra=1),
        record("E-2", "failed"),
        record("E-3", "infra_error", infra=2),
    ]
    assert run_summary(1, runs).model_dump() == {
        "run": 1,
        "complete": 2,
        "infra_errors": 3,
        "failed": 1,
        "ran_by": ["MA"],
    }
    rows = paired_rows(
        [
            label("E-1", "slop", "not_reproduced"),
            label("E-4", "slop", "not_reproduced"),
        ],
        {"full_rag_on": {1: runs}},
    )
    assert rows[0].results == {"full_rag_on": ["not_reproduced"]}
    assert rows[1].results == {"full_rag_on": [None]}
