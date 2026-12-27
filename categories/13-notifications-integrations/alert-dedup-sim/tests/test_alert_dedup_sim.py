"""Unit tests for superai-alert-dedup-sim."""

from __future__ import annotations

import pytest

from src.alert_dedup_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_dedup_policies,
    detect_alert_storms,
    handle_tool_call,
    main,
    render_dedup_report_md,
    simulate_dedup_policy,
)


def _burst_alerts():
    return [
        {"id": f"a{i}", "group": "api-5xx", "ts_seconds": i * 10}
        for i in range(6)
    ] + [
        {"id": "b1", "group": "db-cpu", "ts_seconds": 500},
        {"id": "b2", "group": "db-cpu", "ts_seconds": 510},
    ]


def test_simulate_dedup_policy_batches_and_suppresses():
    res = simulate_dedup_policy(
        _burst_alerts(),
        group_wait_seconds=30,
        cooldown_seconds=300,
        repeat_interval_seconds=1800,
    )
    assert res["input_alert_count"] == 8
    assert res["pages_emitted"] == 2
    assert res["suppressed_alerts"] >= 1
    assert res["page_reduction_pct"] == 75.0


def test_simulate_repeat_notify_after_interval():
    alerts = [
        {"id": "a1", "group": "g", "ts_seconds": 0},
        {"id": "a2", "group": "g", "ts_seconds": 2000},
    ]
    res = simulate_dedup_policy(alerts, group_wait_seconds=0, cooldown_seconds=300, repeat_interval_seconds=1800)
    assert res["pages_emitted"] == 2
    assert res["pages"][1]["reason"] == "repeat_notify"


def test_compare_dedup_policies_ranking():
    comp = compare_dedup_policies(_burst_alerts())
    assert comp["policy_count"] == 3
    pcts = [r["page_reduction_pct"] for r in comp["comparison"]]
    assert pcts == sorted(pcts, reverse=True)


def test_detect_alert_storms_identifies_burst():
    storms = detect_alert_storms(_burst_alerts(), window_seconds=60, storm_threshold=5)
    assert storms["storm_count"] == 1
    assert storms["peak_count"] == 6


def test_detect_alert_storms_none_below_threshold():
    calm = [{"id": "x1", "group": "g", "ts_seconds": 0}, {"id": "x2", "group": "g", "ts_seconds": 300}]
    storms = detect_alert_storms(calm, window_seconds=60, storm_threshold=5)
    assert storms["storm_count"] == 0


def test_render_dedup_report_md():
    doc = render_dedup_report_md(_burst_alerts(), title="Storm Replay")
    assert "# Storm Replay" in doc["markdown"]
    assert "| Policy | Pages Emitted |" in doc["markdown"]


def test_validation_errors():
    with pytest.raises(ValueError):
        simulate_dedup_policy([])
    with pytest.raises(ValueError):
        simulate_dedup_policy(_burst_alerts(), repeat_interval_seconds=0)
    with pytest.raises(ValueError):
        detect_alert_storms(_burst_alerts(), storm_threshold=1)


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-alert-dedup-sim"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("simulate_dedup_policy", {"alerts": _burst_alerts()})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
