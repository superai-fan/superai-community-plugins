"""Unit tests for code-churn-decay."""

from __future__ import annotations

import json
import pytest

from src.code_churn_decay import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_module_churn,
    compute_survival_curve,
    handle_tool_call,
    identify_refactor_hotspots,
    main,
    render_stability_report,
)


SAMPLE_EVENTS = [
    {"module": "auth", "author": "alice", "lines_added": 100, "rewritten_lines": 60, "days_until_rewrite": 5, "same_author": True},
    {"module": "auth", "author": "alice", "lines_added": 100, "rewritten_lines": 40, "days_until_rewrite": 20, "same_author": True},
    {"module": "billing", "author": "bob", "lines_added": 200, "rewritten_lines": 10, "days_until_rewrite": 12, "same_author": False},
    {
        "file": "src/parser/lexer.py",
        "author": "carol",
        "lines_added": 120,
        "rewrites": [{"days_after": 3, "lines": 24}, {"days_after": 45, "lines": 36}],
    },
]


def test_compute_module_churn_calculates_14d_and_30d_rates():
    res = compute_module_churn(SAMPLE_EVENTS)
    assert res["module_count"] == 3
    by_mod = {m["module"]: m for m in res["modules"]}
    assert by_mod["auth"]["churn_14d_pct"] == 30.0
    assert by_mod["auth"]["churn_30d_pct"] == 50.0
    assert by_mod["auth"]["survival_pct"] == 50.0
    assert by_mod["auth"]["stability"] == "unstable"
    assert by_mod["billing"]["churn_30d_pct"] == 5.0
    assert by_mod["billing"]["stability"] == "stable"
    assert by_mod["src/parser"]["churn_14d_pct"] == 20.0
    assert by_mod["src/parser"]["churn_30d_pct"] == 20.0


def test_identify_refactor_hotspots_ranks_auth_first():
    res = identify_refactor_hotspots(SAMPLE_EVENTS, top_n=2, min_lines_added=50)
    assert res["hotspot_count"] == 2
    assert res["hotspots"][0]["module"] == "auth"
    assert res["hotspots"][0]["recommended_action"] == "schedule_refactor"


def test_compute_survival_curve_decays_monotonically():
    curve = compute_survival_curve(SAMPLE_EVENTS, windows=[7, 14, 30, 60], module="src/parser")
    assert curve["total_lines_added"] == 120
    surv = [pt["survival_pct"] for pt in curve["checkpoints"]]
    assert surv == [80.0, 80.0, 80.0, 50.0]


def test_compute_survival_curve_all_modules():
    curve = compute_survival_curve(SAMPLE_EVENTS, windows=[7, 30, 60])
    assert curve["module_filter"] == "all"
    assert curve["checkpoints"][0]["survival_pct"] >= curve["checkpoints"][1]["survival_pct"]
    assert curve["checkpoints"][1]["survival_pct"] >= curve["checkpoints"][2]["survival_pct"]


def test_render_stability_report_markdown():
    rep = render_stability_report(SAMPLE_EVENTS, repo_name="payments-core")
    md = rep["markdown"]
    assert "# Code Churn & Stability Report: payments-core" in md
    assert "Refactor Hotspots" in md
    assert "Survival Curve" in md
    assert "`auth`" in md


def test_empty_events_handled_gracefully():
    res = compute_module_churn([])
    assert res["module_count"] == 0
    assert res["overall_survival_pct"] == 100.0


def test_validation_errors():
    with pytest.raises(ValueError, match="requires 'module' or 'file'"):
        compute_module_churn([{"lines_added": 10}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("identify_refactor_hotspots", {"events": SAMPLE_EVENTS})
    assert res["hotspots"][0]["module"] == "auth"
    assert PLUGIN_ID == "superai-code-churn-decay"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "compute_module_churn",
        "identify_refactor_hotspots",
        "compute_survival_curve",
        "render_stability_report",
    }
