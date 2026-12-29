"""Unit tests for remote-health-qa."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_probe_config,
    compute_probe_timelines,
    handle_tool_call,
    recommend_probe_preset,
    simulate_probe_sequence,
)
from src.remote_health_qa import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-remote-health-qa"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_probe_config",
        "compute_probe_timelines",
        "simulate_probe_sequence",
        "recommend_probe_preset",
    }


def test_audit_probe_config_preset_passes() -> None:
    preset = recommend_probe_preset("fast_api", expected_boot_sec=15)["probes"]
    res = audit_probe_config(preset, expected_boot_sec=15, max_drain_sec=30)
    assert res["passed"] is True
    assert res["counts"]["HIGH"] == 0


def test_audit_probe_config_catches_premature_kill_and_ext_deps() -> None:
    bad = {
        "readiness": {"period_seconds": 10, "timeout_seconds": 10, "failure_threshold": 4, "success_threshold": 1},
        "liveness": {"period_seconds": 5, "timeout_seconds": 2, "failure_threshold": 2, "success_threshold": 2, "checks_external_deps": True},
    }
    res = audit_probe_config(bad, expected_boot_sec=45, max_drain_sec=20)
    assert res["passed"] is False
    ids = {f["rule_id"] for f in res["findings"]}
    assert "RHQ-001" in ids
    assert "RHQ-003" in ids
    assert "RHQ-004" in ids
    assert "RHQ-005" in ids
    assert "RHQ-009" in ids
    assert "RHQ-010" in ids


def test_compute_probe_timelines() -> None:
    probes = recommend_probe_preset("jvm_service")["probes"]
    tl = compute_probe_timelines(probes)
    assert tl["max_boot_allowance_sec"] == 120
    assert tl["readiness_drain_sec"] == 30
    assert tl["liveness_kill_sec"] == 45


def test_simulate_probe_sequence_flapping() -> None:
    seq = ["fail", "fail", "ok", "ok", "fail", "fail", "ok", "ok"]
    sim = simulate_probe_sequence(seq, failure_threshold=2, success_threshold=2, initial_healthy=True)
    assert sim["final_healthy"] is True
    assert sim["transition_count"] == 4
    assert sim["flapping_detected"] is True


def test_recommend_probe_preset_scales_boot_headroom() -> None:
    rec = recommend_probe_preset("fast_api", expected_boot_sec=40)
    assert rec["timelines"]["max_boot_allowance_sec"] >= 60


def test_invalid_workload_and_outcome_raise() -> None:
    with pytest.raises(ValueError, match="Unsupported workload"):
        recommend_probe_preset("mainframe")
    with pytest.raises(ValueError, match="'ok' or 'fail'"):
        simulate_probe_sequence(["maybe"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("recommend_probe_preset", {"workload": "batch_worker"})
    assert res["workload"] == "batch_worker"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
