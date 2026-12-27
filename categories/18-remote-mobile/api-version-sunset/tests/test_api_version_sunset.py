"""Unit tests for api-version-sunset."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_compatibility_matrix,
    build_sunset_notice_plan,
    calculate_sunset_blast_radius,
    evaluate_client_version,
    handle_tool_call,
)
from src.api_version_sunset import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-api-version-sunset"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "evaluate_client_version",
        "calculate_sunset_blast_radius",
        "audit_compatibility_matrix",
        "build_sunset_notice_plan",
    }


def test_evaluate_client_version_all_states() -> None:
    assert evaluate_client_version("2.5.0", "2.0.0", "2.4.0")["action"] == "ok"
    nudge = evaluate_client_version("2.1.0", "2.0.0", "2.4.0", sunset_date="2026-09-01", today="2026-06-15")
    assert nudge["action"] == "soft_nudge"
    assert "Sunset" in nudge["recommended_headers"]

    forced = evaluate_client_version("1.9.0", "2.0.0", "2.4.0")
    assert forced["action"] == "force_upgrade"
    assert forced["blocked"] is True


def test_calculate_sunset_blast_radius_safe_and_hold() -> None:
    cohorts = [
        {"version": "1.9.0", "active_users": 300, "api_version": "v1"},
        {"version": "2.0.0", "active_users": 2700, "api_version": "v2"},
        {"version": "2.4.0", "active_users": 7000, "api_version": "v2"},
    ]
    safe = calculate_sunset_blast_radius(cohorts, "2.0.0", safe_threshold_pct=5.0)
    assert safe["safe_to_enforce"] is True
    assert safe["impacted_pct"] == 3.0

    hold = calculate_sunset_blast_radius(cohorts, "2.4.0", safe_threshold_pct=5.0)
    assert hold["safe_to_enforce"] is False
    assert hold["impacted_pct"] == 30.0


def test_audit_compatibility_matrix_flags_past_sunset_traffic() -> None:
    entries = [
        {"api_version": "v1", "min_client": "1.0.0", "max_client": "1.9.9", "deprecated_on": "2026-01-01", "sunset_on": "2026-05-01", "daily_calls": 450},
        {"api_version": "v2", "min_client": "2.0.0", "max_client": "2.9.9", "deprecated_on": "2026-06-01", "sunset_on": "2026-06-10", "daily_calls": 100},
    ]
    res = audit_compatibility_matrix(entries, today="2026-06-15")
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "AVS-006" in ids
    assert "AVS-007" in ids


def test_audit_compatibility_matrix_clean() -> None:
    entries = [
        {"api_version": "v2", "min_client": "2.0.0", "max_client": "2.9.9", "deprecated_on": "2026-06-01", "sunset_on": "2026-12-01", "daily_calls": 5000}
    ]
    assert audit_compatibility_matrix(entries, today="2026-06-15")["passed"] is True


def test_build_sunset_notice_plan_bilingual() -> None:
    plan = build_sunset_notice_plan("v1", "2026-09-01", "2.0.0")
    assert len(plan["milestones"]) == 5
    assert plan["milestones"][-1]["date"] == "2026-09-01"
    assert "下线" in plan["milestones"][0]["message_zh"]


def test_invalid_semver_raises() -> None:
    with pytest.raises(ValueError, match="Invalid SemVer"):
        evaluate_client_version("two.zero", "2.0.0", "2.1.0")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_sunset_notice_plan", {"api_version": "v1", "sunset_date": "2026-10-01", "min_upgrade_version": "2.0.0"})
    assert len(res["milestones"]) == 5
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
