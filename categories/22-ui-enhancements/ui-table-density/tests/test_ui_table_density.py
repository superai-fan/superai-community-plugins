import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_table_spec,
    estimate_table_viewport,
    export_density_css,
    handle_tool_call,
    plan_sticky_columns,
)
from src.ui_table_density import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-ui-table-density"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_table_spec",
        "plan_sticky_columns",
        "estimate_table_viewport",
        "export_density_css",
    }


def test_audit_table_spec_clean():
    cols = [
        {"name": "Service", "type": "text", "width_px": 180},
        {"name": "Latency", "type": "duration", "align": "right", "width_px": 120},
        {"name": "Rate", "type": "percent", "align": "right", "width_px": 110},
    ]
    res = audit_table_spec(cols, row_height_px=48, font_px=14, has_row_actions=True)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0
    assert res["summary"]["density_tier"] == "comfortable"


def test_audit_table_spec_flags_defects():
    cols = [{"name": f"C{i}", "type": "currency", "align": "left", "tabular_nums": False, "width_px": 120} for i in range(11)]
    cols[0]["width_px"] = 50
    res = audit_table_spec(cols, row_height_px=28, font_px=14, has_row_actions=True, sticky_first_col=False)
    rules = {i["rule"] for i in res["issues"]}
    assert "column-count-overload" in rules
    assert "row-height-cramped" in rules
    assert "touch-target-row-height" in rules
    assert "numeric-not-right-aligned" in rules
    assert "numeric-missing-tabular-nums" in rules
    assert "column-too-narrow" in rules
    assert "missing-sticky-primary-col" in rules
    assert res["summary"]["passed"] is False


def test_plan_sticky_columns():
    cols = [
        {"name": "Account", "priority": 1},
        {"name": "MRR", "priority": 1},
        {"name": "Region", "priority": 2},
        {"name": "Notes", "priority": 3},
    ]
    plan = plan_sticky_columns(cols, has_actions_col=True)
    assert plan["sticky_left"] == ["Account"]
    assert plan["sticky_right"] == ["Actions"]
    assert plan["visible_by_viewport"]["mobile_320"] == ["Account", "MRR"]
    assert plan["visible_by_viewport"]["tablet_768"] == ["Account", "MRR", "Region"]
    assert len(plan["visible_by_viewport"]["desktop_1280"]) == 4


def test_estimate_table_viewport():
    cols = [{"width_px": 200}, {"width_px": 300}]
    compact = estimate_table_viewport(cols, density="compact", viewport_w=400, viewport_h=400)
    spacious = estimate_table_viewport(cols, density="spacious", viewport_w=400, viewport_h=400)
    assert compact["visible_rows"] > spacious["visible_rows"]
    assert compact["horizontal_overflow_px"] == 100
    assert compact["requires_scroll"] is True


def test_export_density_css():
    res = export_density_css(prefix="grid")
    assert ".grid-compact" in res["css"]
    assert ".grid-comfortable" in res["css"]
    assert ".grid-spacious" in res["css"]
    assert "tabular-nums" in res["css"]
    assert "position: sticky" in res["css"]


def test_handle_tool_call_and_errors():
    out = handle_tool_call("export_density_css", {})
    assert ".dt-table" in out["css"]

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})

    with pytest.raises(ValueError, match="non-empty"):
        audit_table_spec([])

    with pytest.raises(ValueError, match="density must be"):
        estimate_table_viewport([{"width_px": 100}], density="tiny")


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "plan_sticky_columns",
        "--args",
        json.dumps({"columns": [{"name": "ID", "priority": 1}], "has_actions_col": True}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["sticky_right"] == ["Actions"]
