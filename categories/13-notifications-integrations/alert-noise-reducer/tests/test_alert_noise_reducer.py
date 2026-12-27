"""Unit tests for alert-noise-reducer."""

from __future__ import annotations

import json

import pytest

from src.alert_noise_reducer import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_maintenance_silences,
    correlate_alert_storms,
    handle_tool_call,
    main,
    rank_noisy_rules,
    suppress_flapping_and_duplicates,
)


def _storm_alerts() -> list[dict[str, object]]:
    return [
        {"id": "a1", "rule": "db_conn_pool", "service": "orders-db", "region": "us-east", "severity": "critical", "timestamp": "2026-06-20T10:00:00Z"},
        {"id": "a2", "rule": "api_5xx", "service": "orders-api", "region": "us-east", "severity": "high", "timestamp": "2026-06-20T10:02:00Z"},
        {"id": "a3", "rule": "checkout_timeout", "service": "checkout", "region": "us-east", "severity": "warning", "timestamp": "2026-06-20T10:04:00Z"},
        {"id": "a4", "rule": "disk_space", "service": "analytics", "region": "eu-west", "severity": "warning", "timestamp": "2026-06-20T10:40:00Z"},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-alert-noise-reducer"
    assert [t["name"] for t in TOOL_SPEC] == [
        "suppress_flapping_and_duplicates",
        "apply_maintenance_silences",
        "correlate_alert_storms",
        "rank_noisy_rules",
    ]


def test_suppress_duplicates_within_window() -> None:
    alerts = [
        {"rule": "cpu_high", "service": "worker", "resource": "n1", "timestamp": "2026-06-20T10:00:00Z", "status": "firing"},
        {"rule": "cpu_high", "service": "worker", "resource": "n1", "timestamp": "2026-06-20T10:04:00Z", "status": "firing"},
        {"rule": "cpu_high", "service": "worker", "resource": "n1", "timestamp": "2026-06-20T10:25:00Z", "status": "firing"},
    ]
    res = suppress_flapping_and_duplicates(alerts, dedup_window_minutes=10)
    assert res["input_alert_count"] == 3
    assert res["duplicates_suppressed"] == 1
    assert res["emitted_alert_count"] == 2
    assert res["noise_reduction_pct"] > 30


def test_suppress_flapping_rule() -> None:
    alerts = [
        {"rule": "mem_spike", "service": "cache", "timestamp": "2026-06-20T10:00:00Z", "status": "firing"},
        {"rule": "mem_spike", "service": "cache", "timestamp": "2026-06-20T10:02:00Z", "status": "resolved"},
        {"rule": "mem_spike", "service": "cache", "timestamp": "2026-06-20T10:04:00Z", "status": "firing"},
        {"rule": "mem_spike", "service": "cache", "timestamp": "2026-06-20T10:06:00Z", "status": "resolved"},
        {"rule": "mem_spike", "service": "cache", "timestamp": "2026-06-20T10:08:00Z", "status": "firing"},
    ]
    res = suppress_flapping_and_duplicates(alerts, flap_threshold_transitions=3, flap_window_minutes=30)
    assert res["flapping_suppressed"] == 2
    assert len(res["flapping_fingerprints"]) == 1
    assert res["flapping_fingerprints"][0]["rule"] == "mem_spike"


def test_apply_maintenance_silences_matches_window_and_labels() -> None:
    alerts = [
        {"rule": "pod_restart", "service": "billing", "region": "us-east", "timestamp": "2026-06-20T02:15:00Z", "labels": {"env": "prod"}},
        {"rule": "pod_restart", "service": "billing", "region": "eu-west", "timestamp": "2026-06-20T02:15:00Z", "labels": {"env": "prod"}},
        {"rule": "pod_restart", "service": "billing", "region": "us-east", "timestamp": "2026-06-20T04:15:00Z", "labels": {"env": "prod"}},
    ]
    windows = [
        {
            "id": "MW-US-01",
            "start_at": "2026-06-20T02:00:00Z",
            "end_at": "2026-06-20T03:00:00Z",
            "services": ["billing"],
            "regions": ["us-east"],
            "match_labels": {"env": "prod"},
        }
    ]
    res = apply_maintenance_silences(alerts, windows)
    assert res["silenced_count"] == 1
    assert res["forwarded_count"] == 2
    assert res["silenced_by_window"] == {"MW-US-01": 1}


def test_apply_maintenance_silences_rejects_bad_window() -> None:
    with pytest.raises(ValueError, match="end_at"):
        apply_maintenance_silences(
            _storm_alerts()[:1],
            [{"start_at": "2026-06-20T05:00:00Z", "end_at": "2026-06-20T04:00:00Z"}],
        )


def test_correlate_alert_storms_identifies_root_cause() -> None:
    deps = {"orders-api": ["orders-db"], "checkout": ["orders-api"]}
    res = correlate_alert_storms(_storm_alerts(), correlation_window_minutes=10, dependencies=deps)
    assert res["incident_cluster_count"] == 2
    assert res["compression_ratio_pct"] == 50.0
    storm = res["clusters"][0]
    assert storm["alert_count"] == 3
    assert storm["probable_root_cause"]["service"] == "orders-db"
    assert storm["probable_root_cause"]["rule"] == "db_conn_pool"


def test_rank_noisy_rules_leaderboard_and_advice() -> None:
    alerts = [
        {"rule": "noisy_cpu", "service": "svc-a", "timestamp": "2026-06-20T10:00:00Z", "status": "firing", "actionable": False},
        {"rule": "noisy_cpu", "service": "svc-a", "timestamp": "2026-06-20T10:02:00Z", "status": "resolved", "actionable": False},
        {"rule": "noisy_cpu", "service": "svc-a", "timestamp": "2026-06-20T10:04:00Z", "status": "firing", "actionable": False},
        {"rule": "noisy_cpu", "service": "svc-a", "timestamp": "2026-06-20T10:06:00Z", "status": "firing", "actionable": False},
        {"rule": "clean_err", "service": "svc-b", "timestamp": "2026-06-20T10:10:00Z", "status": "firing", "actionable": True},
    ]
    res = rank_noisy_rules(alerts, top_n=5)
    assert res["evaluated_rules"] == 2
    top = res["leaderboard"][0]
    assert top["rule"] == "noisy_cpu"
    assert top["fatigue_score"] > res["leaderboard"][1]["fatigue_score"]
    assert any("ticket queue" in rec for rec in top["recommendations"])
    assert any("flapping" in rec for rec in top["recommendations"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("correlate_alert_storms", {"alerts": _storm_alerts()})
    assert out["ok"] is True
    assert out["result"]["input_alert_count"] == 4

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_tool", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
