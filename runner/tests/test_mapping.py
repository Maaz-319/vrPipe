from mapping import (
    ExploitSpecOutputError,
    error_calibrate,
    error_run_result,
    failed_assertions,
    map_calibrate,
    map_run_result,
    split_exchange_seqs,
    stopped_at,
)
from models import Exchange

NAMES = ["log in attacker", "oracle: attacker cannot read the victim's book"]


def step(name, status, assertions=None, error=None):
    return {
        "name": name,
        "actor": "attacker",
        "status": status,
        "http_status": 200,
        "duration_ns": 17_757_347,
        "assertions": assertions or [],
        "error": error,
    }


FAILED_ORACLE = step(
    NAMES[1],
    "failed",
    [
        {
            "kind": "status",
            "passed": False,
            "expected": "401 or 403 or 404",
            "actual": "200",
        },
        {
            "kind": "body.not_contains",
            "passed": False,
            "expected": "not <redacted template value>",
        },
        {"kind": "status", "passed": True, "expected": "200", "actual": "200"},
    ],
)


def run(status, *steps):
    return {"status": status, "steps": list(steps)}


def exchange(seq, target):
    return Exchange(
        seq=seq,
        target=target,
        method="GET",
        path="/x",
        status=200,
        request_headers={},
        request_body=None,
        response_body=None,
        ms=1,
    )


def test_stopped_at_follows_the_flags():
    assert stopped_at({"red": False}) == "RED"
    assert stopped_at({"red": True, "green": False}) == "GREEN"
    assert stopped_at({"red": True, "green": True, "stable": False}) == "STABLE"
    assert stopped_at({"red": True, "green": True, "stable": True}) is None


def test_failed_assertions_only_lists_failures():
    lines = failed_assertions(FAILED_ORACLE)
    assert lines == [
        "status: expected 401 or 403 or 404, got 200",
        "body.not_contains: expected not <redacted template value>",
    ]


def test_calibrate_accepted_maps_four_runs_in_order():
    ok = [step(NAMES[0], "passed"), step(NAMES[1], "passed")]
    raw = {
        "red": True,
        "green": True,
        "stable": True,
        "vulnerable": run("failed", step(NAMES[0], "passed"), FAILED_ORACLE),
        "fixed": [run("passed", *ok), run("passed", *ok), run("passed", *ok)],
    }
    exchanges = [exchange(1, "vulnerable"), exchange(2, "vulnerable")]
    exchanges += [exchange(3 + i, "secure") for i in range(6)]
    result = map_calibrate(raw, NAMES, exchanges, 0, ["exploitspec"], "0.2.0", 5)
    assert result.stopped_at is None
    assert [(r.target, r.run_no, r.status) for r in result.runs] == [
        ("vulnerable", 1, "failed"),
        ("secure", 2, "passed"),
        ("secure", 3, "passed"),
        ("secure", 4, "passed"),
    ]
    vulnerable = result.runs[0]
    assert vulnerable.failed_step == 1
    assert vulnerable.failed_step_is_oracle is True
    assert result.runs[1].failed_step is None
    assert [r.exchange_seqs for r in result.runs] == [[1, 2], [3, 4], [5, 6], [7, 8]]


def test_calibrate_red_failure_has_only_the_vulnerable_run():
    raw = {
        "red": False,
        "green": False,
        "stable": False,
        "vulnerable": run("passed", step(NAMES[0], "passed"), step(NAMES[1], "passed")),
        "fixed": [],
    }
    result = map_calibrate(raw, NAMES, [], 1, [], "0.2.0", 1)
    assert result.stopped_at == "RED"
    assert len(result.runs) == 1
    assert result.runs[0].target == "vulnerable"


def test_calibrate_baseline_error_has_no_fixed_runs():
    raw = {"red": False, "vulnerable": None, "fixed": None, "error": "baseline failed"}
    result = map_calibrate(raw, NAMES, [], 2, [], "0.2.0", 1)
    assert result.stopped_at == "RED"
    assert result.runs == []


def test_steps_after_a_failure_are_filled_from_the_spec_as_skipped():
    raw = {
        "red": True,
        "green": False,
        "stable": False,
        "vulnerable": run("failed", step(NAMES[0], "passed"), FAILED_ORACLE),
        "fixed": [run("failed", step(NAMES[0], "error", error="login refused"))],
    }
    result = map_calibrate(raw, NAMES, [], 1, [], "0.2.0", 1)
    secure = result.runs[1]
    assert [s.status for s in secure.steps] == ["error", "skipped"]
    assert secure.steps[1].name == NAMES[1]
    assert secure.steps[1].is_oracle is True
    assert secure.failed_step == 0
    assert secure.failed_step_is_oracle is False
    assert secure.steps[0].failed_assertions == ["login refused"]
    assert result.stopped_at == "GREEN"


def test_unknown_statuses_become_error():
    raw = {
        "red": True,
        "green": True,
        "stable": True,
        "vulnerable": {
            "status": "weird",
            "steps": [step(NAMES[0], "odd"), step(NAMES[1], "failed")],
        },
        "fixed": [],
    }
    result = map_calibrate(raw, NAMES, [], 0, [], "0.2.0", 1)
    assert result.runs[0].status == "error"
    assert result.runs[0].steps[0].status == "error"


def test_split_exchange_seqs_uses_step_counts_per_run():
    exchanges = [
        exchange(1, "vulnerable"),
        exchange(2, "secure"),
        exchange(3, "secure"),
    ]
    assert split_exchange_seqs(exchanges, [1, 1, 1]) == [[1], [2], [3]]


def test_split_exchange_seqs_keeps_overflow_on_the_last_run():
    exchanges = [
        exchange(1, "vulnerable"),
        exchange(2, "secure"),
        exchange(3, "secure"),
        exchange(4, "secure"),
    ]
    assert split_exchange_seqs(exchanges, [1, 1, 1]) == [[1], [2], [3, 4]]


def test_split_exchange_seqs_keeps_vulnerable_overflow():
    exchanges = [exchange(1, "vulnerable"), exchange(2, "vulnerable")]
    assert split_exchange_seqs(exchanges, [1]) == [[1, 2]]


def test_split_exchange_seqs_never_puts_secure_requests_on_the_vulnerable_run():
    exchanges = [exchange(1, "vulnerable"), exchange(2, "secure")]
    assert split_exchange_seqs(exchanges, [1]) == [[1]]


def test_split_exchange_seqs_with_an_empty_proxy_log():
    assert split_exchange_seqs([], [1, 1, 1]) == [[], [], []]


def test_split_exchange_seqs_without_runs():
    assert split_exchange_seqs([exchange(1, "vulnerable")], []) == []


def test_error_calibrate_marks_a_crash_as_red():
    result = error_calibrate("boom", 2, [], ["exploitspec"], "0.2.0", 5)
    assert result.exit_code == 2
    assert result.stopped_at == "RED"
    assert result.runs == []
    assert result.exchanges == []
    assert result.raw == {"error": "boom"}


def test_error_calibrate_turns_success_without_output_into_a_crash():
    result = error_calibrate("no json", 0, [], [], "0.2.0", 5)
    assert result.exit_code == 2
    assert result.stopped_at == "RED"


def test_error_run_result_is_an_error():
    result = error_run_result("boom", 2, [exchange(1, "vulnerable")], 5)
    assert result.status == "error"
    assert result.exit_code == 2
    assert result.steps == []
    assert [item.seq for item in result.exchanges] == [1]


def test_run_result_maps_the_single_result():
    raw = {
        "passed": 0,
        "failed": 1,
        "errors": 0,
        "results": [run("failed", step(NAMES[0], "passed"), FAILED_ORACLE)],
    }
    result = map_run_result(raw, NAMES, [], 1, 7)
    assert result.status == "failed"
    assert result.failed_step == 1
    assert result.failed_step_is_oracle is True
    assert result.steps[1].duration_ms == 17
    assert result.exit_code == 1


def test_run_result_without_results_is_an_output_error():
    try:
        map_run_result({"results": []}, NAMES, [], 2, 1)
    except ExploitSpecOutputError:
        return
    raise AssertionError("expected ExploitSpecOutputError")
