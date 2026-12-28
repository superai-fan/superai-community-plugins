"""Unit tests for git-release-cad."""

from __future__ import annotations

import json
import pytest

from src.git_release_cad import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_release_cadence,
    compare_dora_periods,
    compute_dora_metrics,
    handle_tool_call,
    main,
    render_dora_report,
)


RELEASES = [
    {"version": "v1.0", "first_commit_at": "2026-10-01T00:00:00Z", "released_at": "2026-10-01T12:00:00Z", "failed": False},
    {"version": "v1.1", "released_at": "2026-10-04T12:00:00Z", "lead_time_hours": 18.0, "failed": False},
    {"version": "v1.2", "released_at": "2026-10-07T12:00:00Z", "lead_time_hours": 24.0, "failed": True},
    {"version": "v1.3", "released_at": "2026-10-10T12:00:00Z", "lead_time_hours": 6.0, "failed": False},
]

INCIDENTS = [
    {"started_at": "2026-10-07T13:00:00Z", "resolved_at": "2026-10-07T14:00:00Z"},
]


def test_compute_dora_metrics_calculates_all_four_kpis():
    m = compute_dora_metrics(RELEASES, incidents=INCIDENTS, window_days=14.0)
    assert m["release_count"] == 4
    assert m["deploys_per_week"] == 2.0
    assert m["change_failure_rate_pct"] == 25.0
    assert m["mttr_hours"] == 1.0
    assert m["tiers"]["deployment_frequency"] == "high"
    assert m["tiers"]["mttr"] == "elite"
    assert m["lead_time_p50_hours"] > 0


def test_compare_dora_periods_identifies_improvements():
    base = compute_dora_metrics(RELEASES, incidents=[{"recovery_hours": 8.0}], window_days=28.0)
    curr = compute_dora_metrics(RELEASES, incidents=[{"recovery_hours": 0.5}], window_days=7.0)
    cmp_res = compare_dora_periods(base, curr)
    assert cmp_res["trends"]["deployment_frequency"] == "improved"
    assert cmp_res["trends"]["mttr"] == "improved"


def test_analyze_release_cadence_detects_steady_gaps():
    cad = analyze_release_cadence(RELEASES)
    assert cad["interval_count"] == 3
    assert cad["avg_gap_days"] == 3.0
    assert cad["regularity"] == "steady"


def test_analyze_release_cadence_insufficient_data():
    cad = analyze_release_cadence([RELEASES[0]])
    assert cad["regularity"] == "insufficient_data"


def test_render_dora_report_markdown():
    rep = render_dora_report(RELEASES, incidents=INCIDENTS, window_days=14.0, team_name="core")
    md = rep["markdown"]
    assert "# DORA Delivery Scorecard: core" in md
    assert "Deployment Frequency" in md
    assert "Release Cadence" in md


def test_empty_releases_handled_gracefully():
    m = compute_dora_metrics([], window_days=30.0)
    assert m["release_count"] == 0
    assert m["deploys_per_week"] == 0.0


def test_validation_errors():
    with pytest.raises(ValueError, match="positive"):
        compute_dora_metrics(RELEASES, window_days=0)
    with pytest.raises(ValueError, match="Invalid ISO timestamp"):
        analyze_release_cadence([{"released_at": "bad-date"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("analyze_release_cadence", {"releases": RELEASES})
    assert res["regularity"] == "steady"
    assert PLUGIN_ID == "superai-git-release-cad"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "compute_dora_metrics",
        "compare_dora_periods",
        "analyze_release_cadence",
        "render_dora_report",
    }
