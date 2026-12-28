"""Unit tests for mobile-release-qa."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_changelog_parity,
    evaluate_release_gate,
    handle_tool_call,
    main,
    render_release_checklist,
    validate_version_bump,
)


def _good_android_manifest() -> dict:
    return {
        "platform": "android",
        "version": "2.4.0",
        "build_number": 240,
        "min_sdk": 26,
        "target_sdk": 35,
        "signed": True,
        "binary_size_mb": 48.5,
        "rollout_pct": 10.0,
        "privacy_declarations": {"data_safety": "No third-party tracking."},
        "changelogs": {
            "en": "- Faster sync\n- Stability fixes",
            "zh": "- 同步提速\n- 稳定性修复",
        },
    }


def test_evaluate_release_gate_go_android() -> None:
    prev = {"version": "2.3.1", "build_number": 235}
    res = evaluate_release_gate(_good_android_manifest(), previous=prev)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["decision"] == "go"
    assert res["readiness_score"] == 100
    assert res["blocker_count"] == 0


def test_evaluate_release_gate_no_go_on_unsigned_and_missing_privacy() -> None:
    m = _good_android_manifest()
    m["signed"] = False
    m["privacy_declarations"] = {}
    res = evaluate_release_gate(m)
    assert res["decision"] == "no_go"
    codes = {c["code"] for c in res["checks"] if c["status"] == "blocker"}
    assert "REL-005" in codes
    assert "REL-007" in codes


def test_evaluate_release_gate_conditional_go_on_rollout_warning() -> None:
    m = _good_android_manifest()
    m["rollout_pct"] = 60.0
    m["binary_size_mb"] = 180.0
    res = evaluate_release_gate(m)
    assert res["decision"] == "conditional_go"
    assert res["warning_count"] == 2


def test_evaluate_release_gate_ios_checks() -> None:
    m = {
        "platform": "ios",
        "version": "1.5.0",
        "build_number": 52,
        "min_os_version": 15.0,
        "signed": True,
        "binary_size_mb": 65.0,
        "rollout_pct": 15.0,
        "privacy_declarations": {"camera": "Scan QR codes", "tracking": "Not used"},
        "changelogs": {"en": "- New widget", "zh": "- 新增小组件"},
    }
    res = evaluate_release_gate(m)
    assert res["decision"] == "go"


def test_compare_changelog_parity_flags_todo_and_mismatch() -> None:
    res = compare_changelog_parity(
        {"en": "- Item 1\n- TODO finish copy", "zh": "- 条目 1"},
        required_locales=["en", "zh", "ja"],
    )
    assert res["parity_ok"] is False
    codes = {f["code"] for f in res["findings"]}
    assert "CLG-001" in codes
    assert "CLG-004" in codes
    assert "CLG-005" in codes


def test_validate_version_bump_rules() -> None:
    ok = validate_version_bump("1.2.3", "1.3.0", 123, 124, expected_bump="minor")
    assert ok["valid"] is True
    assert ok["build_delta"] == 1

    bad = validate_version_bump("1.2.3", "1.2.3", 124, 124)
    assert bad["valid"] is False
    assert len(bad["issues"]) >= 2


def test_render_release_checklist_markdown() -> None:
    out = render_release_checklist(_good_android_manifest())
    assert out["decision"] == "go"
    assert "# Release Gate Checklist: ANDROID 2.4.0 (240)" in out["checklist_markdown"]
    assert "| [x] | REL-005 |" in out["checklist_markdown"]


def test_error_handling_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    with pytest.raises(ValueError):
        evaluate_release_gate({"platform": "desktop"})
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    dispatched = handle_tool_call(
        "validate_version_bump",
        {"prev_version": "1.0.0", "next_version": "1.0.1", "prev_build": 1, "next_build": 2},
    )
    assert dispatched["detected_bump"] == "patch"

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
