import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_reflow_320,
    check_breakpoint_matrix,
    handle_tool_call,
    render_breakpoint_report_svg,
    scan_css_overflow_risks,
)
from src.grid_breakpoint_qa import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-grid-breakpoint-qa"
    assert len(TOOL_SPEC) == 4
    names = [t["name"] for t in TOOL_SPEC]
    assert set(names) == {
        "audit_reflow_320",
        "check_breakpoint_matrix",
        "scan_css_overflow_risks",
        "render_breakpoint_report_svg",
    }


def test_audit_reflow_320_pass_and_fail():
    comps = [
        {"name": "fluid-card", "width": "100%", "max_width": "640px", "padding_x": 16},
        {"name": "fixed-hero", "min_width": "480px", "padding_x": 20},
        {"name": "data-table", "role": "table", "min_width": "600px", "overflow_x": "auto"},
    ]
    res = audit_reflow_320(comps)
    assert res["summary"]["total"] == 3
    assert res["summary"]["passed"] == 1
    assert res["summary"]["exempt"] == 1
    assert res["summary"]["failed"] == 1
    assert res["summary"]["overall_pass"] is False

    by_name = {f["name"]: f for f in res["findings"]}
    assert by_name["fluid-card"]["severity"] == "pass"
    assert by_name["fixed-hero"]["overflow_px"] == 160.0
    assert by_name["fixed-hero"]["severity"] == "critical"
    assert by_name["data-table"]["wcag_1_4_10_pass"] is True


def test_audit_reflow_320_content_box_and_columns():
    comps = [
        {"name": "old-box", "width": 300, "padding_x": 16, "border_x": 2, "box_sizing": "content-box"},
        {"name": "three-col", "columns": 3, "min_col_width": 120, "gap": 12},
        {"name": "role-table-no-scroll", "role": "table", "min_width": 500, "overflow_x": "visible"},
    ]
    res = audit_reflow_320(comps)
    by_name = {f["name"]: f for f in res["findings"]}
    assert by_name["old-box"]["overflow_px"] == 16.0
    assert any("content-box" in r for r in by_name["old-box"]["reasons"])
    assert by_name["three-col"]["outer_required_px"] == 384.0
    assert by_name["role-table-no-scroll"]["severity"] == "critical"
    assert any("overflow-x" in r for r in by_name["role-table-no-scroll"]["reasons"])


def test_audit_reflow_320_rem_override():
    comps = [
        {
            "name": "sidebar",
            "min_width": "24rem",
            "breakpoints": {
                "0": {"min_width": "100%"},
                "768": {"min_width": "24rem"},
            },
        }
    ]
    res_320 = audit_reflow_320(comps, base_font_px=16, target_width=320)
    assert res_320["summary"]["overall_pass"] is True
    res_1024 = audit_reflow_320(comps, base_font_px=16, target_width=1024)
    assert res_1024["summary"]["overall_pass"] is True


def test_check_breakpoint_matrix_progression():
    comps = [
        {"name": "panel", "min_width": 500},
        {"name": "banner", "width": "100%", "max_width": 1200},
    ]
    res = check_breakpoint_matrix(comps, breakpoints=[320, 480, 768, 1280])
    assert res["breakpoints_px"] == [320, 480, 768, 1280]
    by_name = {row["name"]: row for row in res["matrix"]}
    assert by_name["panel"]["first_safe_breakpoint_px"] == 768
    assert by_name["banner"]["first_safe_breakpoint_px"] == 320
    assert res["summary"]["failing_cells"] == 2
    assert res["summary"]["worst_overflow_px"] == 180.0


def test_scan_css_overflow_risks():
    css = """
    /* hero banner */
    .hero {
        width: 420px;
        white-space: nowrap;
    }
    .shell {
        width: 100vw;
        display: flex;
    }
    .grid-bad {
        grid-template-columns: 200px 200px;
    }
    .grid-mm {
        grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
    }
    @media (min-width: 768px) {
        .hero {
            width: 720px;
        }
    }
    """
    res = scan_css_overflow_risks(css)
    rules = {item["rule"] for item in res["issues"]}
    assert "fixed-width-exceeds-320" in rules
    assert "nowrap-without-clip" in rules
    assert "viewport-100vw-overflow" in rules
    assert "flex-nowrap-default" in rules
    assert "grid-fixed-tracks-overflow" in rules
    assert "grid-minmax-exceeds-320" in rules
    # Media-scoped 720px rule must not be flagged as fixed-width-exceeds-320
    fixed_hits = [i for i in res["issues"] if i["rule"] == "fixed-width-exceeds-320"]
    assert len(fixed_hits) == 1
    assert "420px" in fixed_hits[0]["detail"]


def test_render_breakpoint_report_svg_zero_cdn():
    comps = [
        {"name": "header", "width": "100%"},
        {"name": "promo", "min_width": 460},
    ]
    res = render_breakpoint_report_svg(comps, title="QA Reflow Chart")
    svg = res["svg"]
    assert svg.startswith("<svg ")
    assert "</svg>" in svg
    assert "320px" in svg
    assert "QA Reflow Chart" in svg
    assert "https://" not in svg
    assert "<script" not in svg.lower()


def test_handle_tool_call_and_errors():
    out = handle_tool_call("audit_reflow_320", {"components": [{"name": "ok", "width": 280}]})
    assert out["summary"]["overall_pass"] is True

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("no_such_tool", {})

    with pytest.raises(ValueError, match="components must be a list"):
        audit_reflow_320("bad")  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="base_font_px"):
        scan_css_overflow_risks(".a{width:10px}", base_font_px=0)


def test_cli_list_tools_and_invoke(capsys):
    rc = main(["--list-tools"])
    assert rc == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc2 = main([
        "--tool",
        "scan_css_overflow_risks",
        "--args",
        json.dumps({"css": ".box { width: 500px; }"}),
    ])
    assert rc2 == 0
    result = json.loads(capsys.readouterr().out)
    assert result["issue_count"] == 1
