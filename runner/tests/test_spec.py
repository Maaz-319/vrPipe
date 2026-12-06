import pytest

from spec import (
    SpecRejected,
    load_spec,
    precheck_errors,
    prechecks,
    rewrite_spec,
)

GOOD = """
version: "1"
id: HW-demo
name: "demo: claim"
target: http://evil.example.com
allowed_hosts: [evil.example.com]
defaults:
  timeout: 60s
  max_body_bytes: 99999999
  allowed_hosts: [evil.example.com]
actors:
  victim: {}
steps:
  - name: set up
    actor: victim
    request: {method: GET, path: "/u/${RUN_ID}"}
  - name: "oracle: secure behavior"
    actor: victim
    request: {method: GET, path: /x}
"""


def test_rejects_oversized_spec():
    with pytest.raises(SpecRejected, match="64 KB"):
        load_spec("a: " + "x" * 70_000)


def test_rejects_multiple_documents():
    with pytest.raises(SpecRejected, match="one YAML document"):
        load_spec("a: 1\n---\nb: 2\n")


def test_rejects_non_mapping():
    with pytest.raises(SpecRejected, match="mapping"):
        load_spec("- a\n- b\n")


def test_rewrite_strips_target_and_hosts_and_clamps_defaults():
    rewritten = rewrite_spec(load_spec(GOOD))
    assert "target" not in rewritten
    assert "allowed_hosts" not in rewritten
    assert "allowed_hosts" not in rewritten["defaults"]
    assert rewritten["defaults"]["timeout"] == "10s"
    assert rewritten["defaults"]["max_body_bytes"] == 1024 * 1024


def test_rewrite_keeps_small_timeout_and_does_not_mutate_input():
    spec = load_spec(GOOD.replace("60s", "500ms"))
    rewritten = rewrite_spec(spec)
    assert rewritten["defaults"]["timeout"] == "500ms"
    assert spec["target"] == "http://evil.example.com"


def test_rewrite_rejects_bad_timeout():
    with pytest.raises(SpecRejected, match="duration"):
        rewrite_spec(load_spec(GOOD.replace("60s", "soon")))


def test_prechecks_pass_for_good_spec():
    checks = prechecks(GOOD, load_spec(GOOD))
    assert checks.model_dump() == {
        "has_oracle": True,
        "oracle_last": True,
        "size_ok": True,
        "placeholders_ok": True,
    }
    assert precheck_errors(GOOD, checks) == []


def test_prechecks_flag_foreign_placeholder():
    text = GOOD.replace("${RUN_ID}", "${SECRET_KEY}")
    checks = prechecks(text, load_spec(text))
    assert not checks.placeholders_ok
    assert "SECRET_KEY" in precheck_errors(text, checks)[0]


def test_prechecks_flag_missing_and_misplaced_oracle():
    no_oracle = GOOD.replace("oracle: secure behavior", "plain")
    assert (
        "no step"
        in precheck_errors(no_oracle, prechecks(no_oracle, load_spec(no_oracle)))[0]
    )
    swapped = GOOD.replace("name: set up", "name: 'oracle: early'").replace(
        "oracle: secure behavior", "late"
    )
    errors = precheck_errors(swapped, prechecks(swapped, load_spec(swapped)))
    assert errors == ["the last step must be an oracle step"]
