"""Unit tests for remote-backoff-qa."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_retry_policies,
    compute_chain_amplification,
    handle_tool_call,
    main,
    recommend_retry_budget,
    render_retry_report_md,
)


def _good_policies() -> list[dict]:
    return [
        {
            "service": "gateway",
            "max_retries": 2,
            "jitter": "full",
            "base_backoff_ms": 200,
            "cap_backoff_ms": 2000,
            "methods": ["GET"],
            "idempotency_key": True,
            "retry_budget_pct": 10.0,
            "circuit_breaker": True,
        }
    ]


def test_audit_retry_policies_pass() -> None:
    res = audit_retry_policies(_good_policies())
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["findings"] == []


def test_audit_retry_policies_flags_storm_and_post() -> None:
    bad = [
        {
            "service": "payments",
            "max_retries": 6,
            "jitter": "none",
            "base_backoff_ms": 0,
            "methods": ["POST"],
            "idempotency_key": False,
            "retry_budget_pct": 0,
            "circuit_breaker": False,
        }
    ]
    res = audit_retry_policies(bad)
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"RTY-001", "RTY-002", "RTY-003", "RTY-004", "RTY-006", "RTY-008"}.issubset(codes)


def test_compute_chain_amplification_multiplicative() -> None:
    chain = [
        {"service": "edge", "max_retries": 3},
        {"service": "api", "max_retries": 3},
        {"service": "db", "max_retries": 2},
    ]
    res = compute_chain_amplification(chain, failure_rate=0.2)
    assert res["worst_case_amplification"] == 48
    assert res["storm_risk"] == "critical"
    assert res["expected_amplification"] > 1.0


def test_recommend_retry_budget_deep_chain() -> None:
    deep = recommend_retry_budget(chain_depth=4, target_amplification_cap=8.0)
    assert deep["strategy"] == "retry_at_edge_only"
    assert deep["recommended_jitter"] == "full"
    assert deep["recommended_max_retries_per_hop"] == 0

    shallow = recommend_retry_budget(chain_depth=2, target_amplification_cap=9.0)
    assert shallow["strategy"] == "bounded_per_hop"
    assert shallow["recommended_max_retries_per_hop"] == 2


def test_render_retry_report_md_output() -> None:
    out = render_retry_report_md(_good_policies())
    assert out["status"] == "pass"
    assert "# Remote Retry Backoff & Storm Audit" in out["markdown_report"]
    assert "| gateway |" in out["markdown_report"]


def test_audit_warns_on_high_budget_and_inverted_cap() -> None:
    pol = _good_policies()
    pol[0]["retry_budget_pct"] = 40.0
    pol[0]["cap_backoff_ms"] = 100
    res = audit_retry_policies(pol)
    codes = {f["code"] for f in res["findings"]}
    assert {"RTY-005", "RTY-007"}.issubset(codes)


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        compute_chain_amplification([])
    with pytest.raises(ValueError):
        recommend_retry_budget(chain_depth=0)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("audit_retry_policies", {"policies": _good_policies()})
    assert out["status"] == "pass"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
