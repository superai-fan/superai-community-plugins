"""Unit tests for token-tier-audit."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_routing_opportunities,
    breakdown_savings_by_task,
    estimate_quality_risk_bounds,
    handle_tool_call,
    sweep_complexity_thresholds,
)
from src.token_tier_audit import main

SAMPLE_LOGS = [
    {
        "request_id": "r1",
        "task_type": "classify",
        "current_tier": "flagship",
        "complexity_score": 0.15,
        "input_tokens": 100000,
        "output_tokens": 10000,
    },
    {
        "request_id": "r2",
        "task_type": "summarize",
        "current_tier": "flagship",
        "complexity_score": 0.45,
        "input_tokens": 200000,
        "output_tokens": 50000,
    },
    {
        "request_id": "r3",
        "task_type": "coding",
        "current_tier": "flagship",
        "complexity_score": 0.85,
        "input_tokens": 300000,
        "output_tokens": 100000,
        "has_tool_calls": True,
    },
    {
        "request_id": "r4",
        "task_type": "legal_analysis",
        "current_tier": "flagship",
        "complexity_score": 0.10,
        "input_tokens": 100000,
        "output_tokens": 20000,
    },
]


def test_audit_routing_opportunities_protects_and_downgrades() -> None:
    res = audit_routing_opportunities(SAMPLE_LOGS)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["request_count"] == 4
    assert res["downgraded_count"] == 2
    assert res["tier_distribution"] == {"flash": 1, "standard": 1, "flagship": 2}
    assert res["gross_savings_usd"] > 1.0
    by_id = {d["request_id"]: d for d in res["decisions"]}
    assert by_id["r1"]["recommended_tier"] == "flash"
    assert by_id["r2"]["recommended_tier"] == "standard"
    assert by_id["r3"]["recommended_tier"] == "flagship"
    assert by_id["r4"]["reason"] == "protected_task"


def test_tool_calls_and_strict_json_bump_tier() -> None:
    res = audit_routing_opportunities(
        [
            {
                "request_id": "bumped",
                "task_type": "extract",
                "current_tier": "flagship",
                "complexity_score": 0.25,
                "input_tokens": 1000,
                "output_tokens": 200,
                "has_tool_calls": True,
                "requires_strict_json": True,
            }
        ],
        flash_max_complexity=0.35,
    )
    assert res["decisions"][0]["recommended_tier"] == "standard"


def test_estimate_quality_risk_bounds_ordered() -> None:
    res = estimate_quality_risk_bounds(SAMPLE_LOGS, fallback_escalation_rate=0.5)
    bounds = res["bounds"]
    assert bounds["optimistic"]["net_savings_usd"] >= bounds["expected"]["net_savings_usd"]
    assert bounds["expected"]["net_savings_usd"] >= bounds["conservative"]["net_savings_usd"]
    assert bounds["conservative"]["retry_overhead_usd"] >= bounds["optimistic"]["retry_overhead_usd"]


def test_sweep_complexity_thresholds_picks_best_feasible() -> None:
    res = sweep_complexity_thresholds(
        SAMPLE_LOGS,
        candidate_pairs=[[0.1, 0.3], [0.25, 0.55], [0.6, 0.9]],
        max_avg_risk=0.04,
    )
    assert res["candidates_tested"] == 3
    assert res["feasible_count"] >= 1
    assert res["recommended"] is not None
    assert res["recommended"]["avg_quality_risk"] <= 0.04


def test_breakdown_savings_by_task_sorted_desc() -> None:
    res = breakdown_savings_by_task(SAMPLE_LOGS)
    assert res["task_count"] == 4
    savings_list = [t["savings_usd"] for t in res["tasks"]]
    assert savings_list == sorted(savings_list, reverse=True)
    assert res["tasks"][0]["task_type"] == "summarize"


def test_no_upgrade_by_default() -> None:
    res = audit_routing_opportunities(
        [
            {
                "request_id": "stay-flash",
                "task_type": "classify",
                "current_tier": "flash",
                "complexity_score": 0.9,
                "input_tokens": 1000,
                "output_tokens": 100,
            }
        ]
    )
    assert res["decisions"][0]["recommended_tier"] == "flash"
    assert res["decisions"][0]["reason"] == "kept_current_no_upgrade"


def test_validation_errors_including_empty_candidates() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        audit_routing_opportunities([])
    with pytest.raises(ValueError, match="flash_max_complexity"):
        audit_routing_opportunities(SAMPLE_LOGS, flash_max_complexity=0.8, standard_max_complexity=0.4)
    with pytest.raises(ValueError, match="non-empty"):
        sweep_complexity_thresholds(SAMPLE_LOGS, candidate_pairs=[])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("breakdown_savings_by_task", {"logs": SAMPLE_LOGS})
    assert out["task_count"] == 4
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
