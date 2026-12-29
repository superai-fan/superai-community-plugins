"""Unit tests for review_sla_metric."""

from __future__ import annotations

import json
import pytest

from src.review_sla_metric import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_cycle_metrics,
    compute_reviewer_gini,
    handle_tool_call,
    identify_review_bottlenecks,
    main,
    render_sla_dashboard,
)

SAMPLE_PRS = [
    {"id": "101", "reviewer": "alice", "lines_changed": 120, "first_review_hours": 1.0, "merge_hours": 6.0, "rounds": 1},
    {"id": "102", "reviewer": "alice", "lines_changed": 500, "first_review_hours": 8.0, "merge_hours": 30.0, "rounds": 3},
    {"id": "103", "reviewer": "alice", "lines_changed": 450, "first_review_hours": 6.0, "merge_hours": 12.0, "rounds": 4},
    {"id": "104", "reviewer": "bob", "lines_changed": 80, "first_review_hours": 2.0, "merge_hours": 5.0, "rounds": 1},
]


def test_compute_cycle_metrics_percentiles_and_sla() -> None:
    res = compute_cycle_metrics(SAMPLE_PRS, first_review_sla_hours=4.0, merge_sla_hours=24.0)
    assert res["pr_count"] == 4
    assert res["first_review_hours"]["breach_count"] == 2
    assert res["first_review_hours"]["compliance_pct"] == 50.0
    assert res["merge_hours"]["breach_count"] == 1
    assert res["pickup_breach_prs"] == ["102", "103"]
    assert res["merge_breach_prs"] == ["102"]


def test_compute_reviewer_gini_balanced_and_skewed() -> None:
    skewed = compute_reviewer_gini(SAMPLE_PRS)
    assert skewed["reviewer_count"] == 2
    assert skewed["gini_coefficient"] == 0.25

    even = [
        {"reviewer": "a", "first_review_hours": 1, "merge_hours": 2},
        {"reviewer": "b", "first_review_hours": 1, "merge_hours": 2},
    ]
    res_even = compute_reviewer_gini(even)
    assert res_even["gini_coefficient"] == 0.0
    assert res_even["balance_status"] == "balanced"


def test_identify_review_bottlenecks_flags_multiple() -> None:
    res = identify_review_bottlenecks(SAMPLE_PRS)
    phases = {b["phase"] for b in res["bottlenecks"]}
    assert "pickup_wait" in phases
    assert "review_churn" in phases
    assert "oversized_prs" in phases


def test_render_sla_dashboard_markdown() -> None:
    res = render_sla_dashboard(SAMPLE_PRS)
    md = res["markdown"]
    assert "## Review SLA Scorecard" in md
    assert "Time to First Review" in md
    assert "Bottlenecks" in md


def test_healthy_dataset_reports_no_bottlenecks() -> None:
    healthy = [
        {"reviewer": "a", "lines_changed": 50, "first_review_hours": 0.5, "merge_hours": 4.0, "rounds": 1},
        {"reviewer": "b", "lines_changed": 60, "first_review_hours": 1.0, "merge_hours": 5.0, "rounds": 1},
    ]
    res = identify_review_bottlenecks(healthy)
    assert res["dominant_bottleneck"] == "none"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        compute_cycle_metrics([])
    with pytest.raises(ValueError):
        compute_cycle_metrics(SAMPLE_PRS, first_review_sla_hours=0)
    with pytest.raises(ValueError):
        compute_cycle_metrics([{"first_review_hours": -2}])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_single_pr_percentiles() -> None:
    res = compute_cycle_metrics([{"first_review_hours": 3.5, "merge_hours": 7.0}])
    assert res["first_review_hours"]["p50"] == 3.5
    assert res["first_review_hours"]["p90"] == 3.5


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-review-sla-metric"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compute_reviewer_gini", {"prs": SAMPLE_PRS})
    assert out["reviewer_count"] == 2

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
