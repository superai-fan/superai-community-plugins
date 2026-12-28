"""Unit tests for quota-burst-audit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    attribute_spike_causes,
    detect_breach_episodes,
    generate_burst_audit_report,
    handle_tool_call,
    recommend_burst_caps,
)
from src.quota_burst_audit import main


def _buckets() -> list[dict]:
    return [
        {"bucket": "10:00", "units": 80},
        {"bucket": "10:01", "units": 150},
        {"bucket": "10:02", "units": 200},
        {"bucket": "10:03", "units": 90},
        {"bucket": "10:04", "units": 130},
    ]


def _events() -> list[dict]:
    return [
        {"bucket": "10:01", "caller": "svc_a", "route": "/chat", "units": 90, "is_retry": False},
        {"bucket": "10:01", "caller": "svc_a", "route": "/chat", "units": 60, "is_retry": True},
        {"bucket": "10:02", "caller": "svc_b", "route": "/embed", "units": 120, "is_retry": False},
        {"bucket": "10:02", "caller": "svc_a", "route": "/chat", "units": 80, "is_retry": True},
        {"bucket": "10:00", "caller": "svc_c", "route": "/health", "units": 80, "is_retry": False},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-quota-burst-audit"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "detect_breach_episodes",
        "attribute_spike_causes",
        "recommend_burst_caps",
        "generate_burst_audit_report",
    }


def test_detect_breach_episodes_groups_consecutive():
    res = detect_breach_episodes(_buckets(), quota_limit=100, unit_cost_usd=0.05)
    assert res["episode_count"] == 2
    assert res["breach_bucket_count"] == 3
    assert res["total_excess_units"] == pytest.approx(180.0)
    assert res["total_excess_cost_usd"] == pytest.approx(9.0)
    assert res["episodes"][0]["peak_multiple"] == pytest.approx(2.0)


def test_no_breaches_edge_case():
    res = detect_breach_episodes([{"bucket": "10:00", "units": 50}], quota_limit=100)
    assert res["episode_count"] == 0
    assert res["total_excess_units"] == 0.0


def test_attribute_spike_causes_and_retry_storm():
    res = attribute_spike_causes(_events(), breach_buckets=["10:01", "10:02"])
    assert res["matched_events"] == 4
    assert res["retry_storm_detected"] is True
    assert res["top_callers"][0]["caller"] == "svc_a"
    assert res["top_routes"][0]["route"] == "/chat"


def test_recommend_burst_caps_with_ceiling():
    res = recommend_burst_caps(_buckets(), sustained_percentile=0.8, burst_headroom_multiplier=1.25)
    assert res["recommended_burst_cap"] >= res["recommended_sustained_cap"]

    capped = recommend_burst_caps(_buckets(), hard_ceiling=120.0)
    assert capped["recommended_burst_cap"] <= 120.0


def test_generate_burst_audit_report_and_dispatch():
    report = handle_tool_call(
        "generate_burst_audit_report",
        {"buckets": _buckets(), "events": _events(), "quota_limit": 100, "unit_cost_usd": 0.01},
    )
    assert report["breaches"]["episode_count"] == 2
    assert report["attribution"]["retry_storm_detected"] is True
    assert len(report["actions"]) >= 2


def test_report_without_events():
    report = generate_burst_audit_report([{"bucket": "10:00", "units": 20}], quota_limit=100)
    assert report["attribution"] is None
    assert "within configured quota limits" in report["actions"][0]


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        detect_breach_episodes([], 100)
    with pytest.raises(ValueError):
        detect_breach_episodes(_buckets(), quota_limit=0)
    with pytest.raises(ValueError):
        attribute_spike_causes([])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
