import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_screen_density,
    compare_density_variants,
    handle_tool_call,
    render_density_gauge_svg,
    suggest_progressive_disclosure,
)
from src.ui_density_audit import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-ui-density-audit"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_screen_density",
        "compare_density_variants",
        "suggest_progressive_disclosure",
        "render_density_gauge_svg",
    }


def test_audit_screen_density_balanced():
    widgets = [
        {"type": "kpi", "label": "Revenue"},
        {"type": "kpi", "label": "Active Users"},
        {"type": "chart", "label": "Growth", "series": 2},
    ]
    res = audit_screen_density(widgets, screen_name="Exec", primary_ctas=1)
    assert res["metrics"]["band"] == "balanced"
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0


def test_audit_screen_density_overloaded():
    widgets = [{"type": "kpi", "label": f"K{i}"} for i in range(11)] + [
        {"type": "chart", "label": "Busy", "series": 7},
        {"type": "table", "label": "Wide", "columns": 12},
        {"type": "filter", "label": "Filters", "controls": 7},
        {"type": "banner", "label": "B1"},
        {"type": "banner", "label": "B2"},
    ]
    res = audit_screen_density(widgets, primary_ctas=3, whitespace_ratio=0.12)
    rules = {i["rule"] for i in res["issues"]}
    assert "too-many-kpis" in rules
    assert "chart-too-many-series" in rules
    assert "table-too-many-columns" in rules
    assert "filter-bar-overload" in rules
    assert "banner-stacking" in rules
    assert "competing-primary-ctas" in rules
    assert "low-whitespace-ratio" in rules
    assert res["metrics"]["band"] == "overloaded"
    assert res["summary"]["passed"] is False


def test_compare_density_variants():
    res = compare_density_variants([
        {"name": "Heavy", "widgets": [{"type": "kpi"}] * 8 + [{"type": "table", "columns": 10}], "primary_ctas": 3},
        {"name": "Trim", "widgets": [{"type": "kpi"}] * 3 + [{"type": "chart", "series": 2}], "primary_ctas": 1},
    ])
    assert res["recommended"] == "Trim"
    assert res["score_spread"] > 0


def test_suggest_progressive_disclosure():
    widgets = [
        {"label": "MRR", "priority": "critical"},
        {"label": "Churn", "priority": "high"},
        {"label": "Cohort", "priority": "medium"},
        {"label": "Raw Audit", "priority": "low"},
    ]
    res = suggest_progressive_disclosure(widgets, max_above_fold=2)
    assert res["tiers"]["above_fold"] == ["MRR", "Churn"]
    assert res["tiers"]["tab_or_section"] == ["Cohort"]
    assert res["tiers"]["drawer_or_modal"] == ["Raw Audit"]


def test_render_density_gauge_svg_zero_cdn():
    res = render_density_gauge_svg([{"type": "kpi", "label": "A"}], screen_name="Home")
    assert res["svg"].startswith("<svg ")
    assert "</svg>" in res["svg"]
    assert "https://" not in res["svg"]
    assert "Home Density Score" in res["svg"]


def test_handle_tool_call_and_errors():
    out = handle_tool_call("audit_screen_density", {"widgets": [{"type": "kpi"}]})
    assert out["summary"]["passed"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bogus", {})

    with pytest.raises(ValueError, match="at least 2"):
        compare_density_variants([{"name": "OnlyOne", "widgets": []}])


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "suggest_progressive_disclosure",
        "--args",
        json.dumps({"widgets": [{"label": "Main", "priority": "high"}]}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["tiers"]["above_fold"] == ["Main"]
