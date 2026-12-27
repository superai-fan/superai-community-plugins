"""Unit tests for mobile-biometric-qa."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_session_policy,
    check_refresh_race,
    handle_tool_call,
    recommend_security_profile,
    simulate_lock_flow,
)
from src.mobile_biometric_qa import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mobile-biometric-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_session_policy",
        "simulate_lock_flow",
        "check_refresh_race",
        "recommend_security_profile",
    }


def test_audit_session_policy_preset_passes() -> None:
    preset = recommend_security_profile("enterprise")["policy"]
    res = audit_session_policy(preset, tier="enterprise")
    assert res["passed"] is True
    assert res["findings"] == []


def test_audit_session_policy_flags_gaps() -> None:
    weak = {
        "idle_timeout_sec": 3600,
        "background_grace_sec": 600,
        "absolute_session_ttl_sec": 7200,
        "biometric_enabled": True,
        "pin_fallback": False,
        "max_failed_attempts": 20,
        "blur_app_switcher": False,
        "refresh_mutex": False,
        "require_reauth_on_biometric_change": False,
    }
    res = audit_session_policy(weak, tier="enterprise")
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "MBQ-006" in ids
    assert "MBQ-007" in ids
    assert "MBQ-008" in ids
    assert "MBQ-009" in ids
    assert "MBQ-010" in ids


def test_simulate_lock_flow_grace_and_lock() -> None:
    pol = recommend_security_profile("enterprise")["policy"]
    events = [
        {"type": "background", "elapsed_sec": 0},
        {"type": "foreground", "elapsed_sec": 60},  # > 30s grace -> locked
        {"type": "unlock_biometric", "elapsed_sec": 2},
    ]
    sim = simulate_lock_flow(pol, events)
    assert sim["trace"][1]["state"] == "locked"
    assert sim["final_state"] == "unlocked"


def test_simulate_lock_flow_forced_logout_on_fails() -> None:
    pol = recommend_security_profile("high_assurance")["policy"]
    events = [
        {"type": "idle", "elapsed_sec": 150},
        {"type": "fail_auth", "elapsed_sec": 1},
        {"type": "fail_auth", "elapsed_sec": 1},
        {"type": "fail_auth", "elapsed_sec": 1},
    ]
    sim = simulate_lock_flow(pol, events)
    assert sim["final_state"] == "logged_out"
    assert sim["trace"][-1]["note"] == "max_failed_attempts_forced_logout"


def test_check_refresh_race_mutex_protection() -> None:
    unsafe = check_refresh_race([0, 50, 100], refresh_duration_ms=300, refresh_mutex=False)
    assert unsafe["token_revocation_risk"] is True
    assert unsafe["verdict"] == "RACE_RISK"

    safe = check_refresh_race([0, 50, 100], refresh_duration_ms=300, refresh_mutex=True)
    assert safe["token_revocation_risk"] is False
    assert safe["verdict"] == "SAFE"


def test_invalid_tier_raises() -> None:
    with pytest.raises(ValueError, match="Unsupported tier"):
        recommend_security_profile("unknown")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("recommend_security_profile", {"tier": "consumer"})
    assert res["tier"] == "consumer"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
