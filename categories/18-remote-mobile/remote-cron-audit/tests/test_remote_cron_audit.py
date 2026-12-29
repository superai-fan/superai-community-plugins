"""Unit tests for remote-cron-audit."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cron_locks,
    handle_tool_call,
    main,
    recommend_lease_settings,
    render_cron_audit_report,
    simulate_lock_contention,
)


def _good_job() -> dict:
    return {
        "id": "billing-sync",
        "interval_s": 300,
        "p95_duration_s": 25,
        "p99_duration_s": 40,
        "lock_ttl_s": 120,
        "clock_skew_s": 2,
        "max_retries": 2,
        "retry_delay_s": 15,
        "idempotent": True,
        "replica_count": 2,
        "owner": "platform-sre",
    }


def test_audit_cron_locks_pass() -> None:
    res = audit_cron_locks([_good_job()])
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["score"] == 100
    assert res["findings"] == []


def test_audit_cron_locks_flags_expiry_overlap_and_non_idempotent() -> None:
    bad = {
        "id": "report-gen",
        "interval_s": 60,
        "p95_duration_s": 65,
        "p99_duration_s": 90,
        "lock_ttl_s": 30,
        "clock_skew_s": 20,
        "max_retries": 5,
        "retry_delay_s": 15,
        "idempotent": False,
        "replica_count": 1,
        "owner": "",
    }
    res = audit_cron_locks([bad])
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"CRN-001", "CRN-002", "CRN-003", "CRN-004", "CRN-005", "CRN-006", "CRN-007"}.issubset(codes)


def test_audit_auto_renew_skips_expiry_critical() -> None:
    j = _good_job()
    j["p99_duration_s"] = 200
    j["lock_ttl_s"] = 45
    j["auto_renew"] = True
    res = audit_cron_locks([j])
    assert not any(f["code"] == "CRN-001" for f in res["findings"])


def test_simulate_lock_contention_counts_events() -> None:
    res = simulate_lock_contention(interval_s=60, lock_ttl_s=45, durations_s=[20, 75, 10, 50], clock_skew_s=5)
    assert res["overlap_count"] == 1
    assert res["lock_lost_count"] == 2
    assert len(res["events"]) == 3


def test_recommend_lease_settings_fixed_and_auto_renew() -> None:
    fixed = recommend_lease_settings(p99_duration_s=40, clock_skew_s=3, safety_factor=1.5)
    assert fixed["recommended_lock_ttl_s"] == 66
    assert fixed["recommended_heartbeat_s"] == 0

    renew = recommend_lease_settings(p99_duration_s=400, clock_skew_s=3, auto_renew=True)
    assert renew["recommended_heartbeat_s"] > 0
    assert renew["recommended_lock_ttl_s"] < 400


def test_render_cron_audit_report_markdown() -> None:
    out = render_cron_audit_report([_good_job()])
    assert out["status"] == "pass"
    assert "# Distributed Cron Lock Audit Report" in out["markdown_report"]
    assert "| billing-sync |" in out["markdown_report"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        audit_cron_locks([{"id": "x", "interval_s": 0, "lock_ttl_s": 10}])
    with pytest.raises(ValueError):
        recommend_lease_settings(p99_duration_s=0)


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("recommend_lease_settings", {"p99_duration_s": 20})
    assert out["recommended_lock_ttl_s"] >= 30

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
