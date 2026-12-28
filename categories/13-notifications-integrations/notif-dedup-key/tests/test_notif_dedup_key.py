"""Unit tests for superai-notif-dedup-key."""

from __future__ import annotations

import pytest

from src.notif_dedup_key import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_alert_fingerprints,
    evaluate_grouping_key,
    handle_tool_call,
    main,
    recommend_best_group_by,
    simulate_time_bucket_grouping,
)


def _sample_alerts():
    return [
        {"id": "a1", "labels": {"service": "api", "region": "us", "pod": "p1"}, "fault_id": "f-us", "timestamp_seconds": 100},
        {"id": "a2", "labels": {"service": "api", "region": "us", "pod": "p2"}, "fault_id": "f-us", "timestamp_seconds": 160},
        {"id": "a3", "labels": {"service": "api", "region": "eu", "pod": "p3"}, "fault_id": "f-eu", "timestamp_seconds": 180},
        {"id": "a4", "labels": {"service": "api", "region": "eu", "pod": "p4"}, "fault_id": "f-eu", "timestamp_seconds": 210},
    ]


def test_compute_alert_fingerprints_deterministic():
    alerts = _sample_alerts()
    r1 = compute_alert_fingerprints(alerts, ["service", "region"])
    r2 = compute_alert_fingerprints(alerts, ["region", "service"])
    assert r1["group_count"] == 2
    assert r1["clusters"] == r2["clusters"]


def test_evaluate_grouping_key_detects_over_merge():
    alerts = _sample_alerts()
    coarse = evaluate_grouping_key(alerts, ["service"])
    assert coarse["group_count"] == 1
    assert coarse["over_merged_groups"] == 1
    assert coarse["purity"] == 0.5

    exact = evaluate_grouping_key(alerts, ["service", "region"])
    assert exact["group_count"] == 2
    assert exact["over_merged_groups"] == 0
    assert exact["purity"] == 1.0
    assert exact["noise_reduction_pct"] == 50.0


def test_evaluate_grouping_key_without_ground_truth():
    alerts = [
        {"id": "1", "labels": {"svc": "db", "host": "h1"}},
        {"id": "2", "labels": {"svc": "db", "host": "h2"}},
    ]
    res = evaluate_grouping_key(alerts, ["svc"])
    assert res["has_ground_truth_faults"] is False
    assert res["noise_reduction_pct"] == 50.0


def test_recommend_best_group_by_auto_subsets():
    alerts = _sample_alerts()
    rec = recommend_best_group_by(alerts, max_keys=2, min_purity=0.95)
    assert rec["evaluated_count"] >= 3
    best = rec["recommended"]
    assert best["purity"] == 1.0
    assert best["group_by"] in (["region"], ["region", "service"])


def test_recommend_best_group_by_explicit_candidates():
    alerts = _sample_alerts()
    rec = recommend_best_group_by(
        alerts,
        candidates=[["service"], ["service", "region"], ["service", "region", "pod"]],
        min_purity=1.0,
    )
    assert rec["recommended"]["group_by"] == ["region", "service"]
    assert rec["recommended"]["composite_score"] == 1.0


def test_simulate_time_bucket_grouping_separates_recurring_faults():
    alerts = [
        {"id": "a1", "labels": {"service": "api"}, "fault_id": "f1", "timestamp_seconds": 0},
        {"id": "a2", "labels": {"service": "api"}, "fault_id": "f2", "timestamp_seconds": 3600},
    ]
    res = simulate_time_bucket_grouping(alerts, ["service"], bucket_minutes=15)
    assert res["unbounded"]["purity"] == 0.5
    assert res["bucketed"]["purity"] == 1.0
    assert res["purity_delta"] == 0.5
    assert res["group_delta"] == 1


def test_validation_errors():
    with pytest.raises(ValueError):
        evaluate_grouping_key([], ["service"])
    with pytest.raises(ValueError):
        recommend_best_group_by(_sample_alerts(), min_purity=1.5)
    with pytest.raises(ValueError):
        simulate_time_bucket_grouping(_sample_alerts(), ["service"], bucket_minutes=0)


def test_dispatch_and_cli_listing(capsys):
    assert PLUGIN_ID == "superai-notif-dedup-key"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("evaluate_grouping_key", {"alerts": _sample_alerts(), "group_by": ["service", "region"]})
    assert ok["ok"] is True
    assert handle_tool_call("no_such_tool", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
