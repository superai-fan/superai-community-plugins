"""Unit tests for win-cron-drift."""

from __future__ import annotations

import json
import pytest

from src.win_cron_drift import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_validity_window,
    check_dst_consistency,
    compare_clock_snapshots,
    estimate_drift_rate,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-win-cron-drift"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compare_clock_snapshots",
        "estimate_drift_rate",
        "audit_validity_window",
        "check_dst_consistency",
    }


def test_compare_clock_snapshots_synced_and_skewed() -> None:
    synced = compare_clock_snapshots("2026-12-26T10:00:00Z", "2026-12-26T18:00:00.5+08:00")
    assert synced["status"] == "synced"
    assert synced["timezone_mismatch"] is True

    severe = compare_clock_snapshots("2026-12-26T10:00:00+00:00", "2026-12-26T10:00:45+00:00")
    assert severe["status"] == "severe_skew"
    assert severe["skew_seconds"] == 45.0


def test_estimate_drift_rate() -> None:
    res = estimate_drift_rate([
        {"host_epoch": 1000, "wsl_epoch": 1000},
        {"host_epoch": 4600, "wsl_epoch": 4612},
    ])
    assert res["elapsed_hours"] == 1.0
    assert res["drift_sec_per_hour"] == 12.0
    assert res["severity"] == "error"


def test_estimate_drift_rate_validation() -> None:
    with pytest.raises(ValueError):
        estimate_drift_rate([{"host_epoch": 10, "wsl_epoch": 10}])


def test_audit_validity_window() -> None:
    res = audit_validity_window(skew_seconds=35, jwt_leeway_sec=10, hmac_window_sec=300, tls_margin_sec=60)
    assert res["all_safe"] is False
    assert res["failing_checks"] == ["jwt_leeway"]

    bad = audit_validity_window(skew_seconds=500)
    assert len(bad["failing_checks"]) == 3


def test_check_dst_consistency() -> None:
    res = check_dst_consistency([
        {"env": "host", "local_iso": "2026-07-01T12:00:00+00:00", "expected_offset_min": 60},
        {"env": "wsl", "local_iso": "2026-07-01T13:00:00+01:00", "expected_offset_min": 60},
    ])
    assert res["consistent"] is False
    codes = {f["code"] for f in res["findings"]}
    assert {"OFFSET_MISMATCH", "CROSS_ENV_TIMEZONE_DRIFT"} <= codes


def test_check_dst_consistency_clean() -> None:
    res = check_dst_consistency([
        {"env": "host", "local_iso": "2026-12-26T10:00:00+08:00", "expected_offset_min": 480},
        {"env": "wsl", "local_iso": "2026-12-26T10:00:00+08:00", "expected_offset_min": 480},
    ])
    assert res["consistent"] is True


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("audit_validity_window", {"skew_seconds": 1})
    assert res["all_safe"] is True
    with pytest.raises(ValueError):
        handle_tool_call("unknown", {})
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
