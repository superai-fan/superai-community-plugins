"""Unit tests for remote-config-qa."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_feature_flags,
    detect_flag_cycles,
    handle_tool_call,
    main,
    render_flag_cleanup_md,
    simulate_flag_eval,
)


def _clean_flags() -> list[dict]:
    return [
        {
            "key": "new_ui",
            "rollout_pct": 50.0,
            "owner": "mobile-team",
            "created_at": "2026-12-01",
            "expires_at": "2027-03-01",
            "risk_tier": "high",
            "kill_switch": True,
            "segments": ["beta"],
        }
    ]


def test_audit_feature_flags_pass() -> None:
    res = audit_feature_flags(_clean_flags(), reference_date="2026-12-26", active_segments=["beta"])
    assert res["plugin_id"] == PLUGIN_ID
    assert res["status"] == "pass"
    assert res["findings"] == []


def test_audit_feature_flags_catches_stale_expired_killswitch_and_segments() -> None:
    flags = [
        {
            "key": "old_checkout",
            "rollout_pct": 100.0,
            "owner": "",
            "created_at": "2026-01-01",
            "expires_at": "2026-12-01",
            "risk_tier": "critical",
            "kill_switch": False,
            "segments": ["retired_seg"],
            "depends_on": ["missing_parent"],
        }
    ]
    res = audit_feature_flags(flags, reference_date="2026-12-26", stale_days=90, active_segments=["prod"])
    assert res["status"] == "fail"
    codes = {f["code"] for f in res["findings"]}
    assert {"FLG-001", "FLG-002", "FLG-003", "FLG-004", "FLG-005", "FLG-007"}.issubset(codes)


def test_detect_flag_cycles_detects_loop() -> None:
    flags = [
        {"key": "a", "depends_on": ["b"]},
        {"key": "b", "depends_on": ["a"]},
    ]
    res = detect_flag_cycles(flags)
    assert res["has_cycle"] is True
    assert len(res["cycles"]) == 1


def test_simulate_flag_eval_deterministic_and_prereq() -> None:
    flags = [
        {"key": "parent", "rollout_pct": 100.0, "segments": ["beta"]},
        {"key": "child", "rollout_pct": 100.0, "depends_on": ["parent"]},
    ]
    on = simulate_flag_eval(flags, "child", "u1", segment="beta")
    off = simulate_flag_eval(flags, "child", "u1", segment="free")
    assert on["enabled"] is True
    assert off["enabled"] is False
    assert "prerequisite_off" in off["reason"]


def test_simulate_flag_eval_cycle_safe() -> None:
    flags = [{"key": "a", "depends_on": ["b"]}, {"key": "b", "depends_on": ["a"]}]
    res = simulate_flag_eval(flags, "a", "u1")
    assert res["enabled"] is False


def test_render_flag_cleanup_md_report() -> None:
    out = render_flag_cleanup_md([{"key": "f1", "rollout_pct": 100.0, "created_at": "2026-01-01"}], reference_date="2026-12-26")
    assert "# Feature-Flag Cleanup Report (2026-12-26)" in out["markdown_report"]
    assert "`f1`" in out["markdown_report"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError):
        audit_feature_flags([], stale_days=0)
    with pytest.raises(ValueError):
        simulate_flag_eval([], "missing", "u1")


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})
    out = handle_tool_call("detect_flag_cycles", {"flags": _clean_flags()})
    assert out["has_cycle"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
