import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_loading_specs,
    compute_flicker_savings,
    handle_tool_call,
    recommend_loading_pattern,
    render_skeleton_svg,
)
from src.ui_loading_budget import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-ui-loading-budget"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "recommend_loading_pattern",
        "audit_loading_specs",
        "render_skeleton_svg",
        "compute_flicker_savings",
    }


def test_recommend_loading_pattern_tiers():
    assert recommend_loading_pattern(100)["recommended_pattern"] == "none"
    assert recommend_loading_pattern(600)["recommended_pattern"] == "spinner"
    assert recommend_loading_pattern(2500, known_layout=True)["recommended_pattern"] == "skeleton"
    long_rec = recommend_loading_pattern(15000)
    assert long_rec["recommended_pattern"] == "determinate_bar"
    assert long_rec["needs_cancel"] is True


def test_audit_loading_specs_clean():
    specs = [
        {
            "name": "dashboard",
            "p95_ms": 2200,
            "pattern": "skeleton",
            "known_layout": True,
            "show_delay_ms": 150,
            "min_display_ms": 500,
            "aria_busy": True,
            "reduced_motion": True,
            "timeout_fallback": True,
        }
    ]
    res = audit_loading_specs(specs)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0


def test_audit_loading_specs_flags_defects():
    specs = [
        {"name": "fast", "p95_ms": 80, "pattern": "spinner", "show_delay_ms": 0, "min_display_ms": 0},
        {"name": "export", "p95_ms": 14000, "pattern": "spinner", "show_delay_ms": 0, "min_display_ms": 0},
        {"name": "feed", "p95_ms": 1800, "pattern": "skeleton", "show_delay_ms": 200, "min_display_ms": 400},
    ]
    res = audit_loading_specs(specs)
    rules = {i["rule"] for i in res["issues"]}
    assert "unnecessary-loader-fast-path" in rules
    assert "long-task-lacks-progress" in rules
    assert "missing-cancel-action" in rules
    assert "missing-timeout-fallback" in rules
    assert "skeleton-missing-reduced-motion" in rules
    assert "missing-aria-busy" in rules
    assert res["summary"]["passed"] is False


def test_render_skeleton_svg_zero_cdn():
    lst = render_skeleton_svg(rows=4, variant="list", label="Loading feed")
    assert lst["svg"].count("<circle") == 4
    assert 'aria-busy="true"' in lst["svg"]
    assert "https://" not in lst["svg"]

    card = render_skeleton_svg(variant="card")
    assert card["svg"].count("<rect ") >= 3


def test_compute_flicker_savings():
    res = compute_flicker_savings([50, 120, 180, 400, 900], show_delay_ms=200)
    assert res["suppressed_flashes"] == 3
    assert res["shown_loaders"] == 2
    assert res["flicker_avoided_pct"] == 60.0


def test_handle_tool_call_and_errors():
    out = handle_tool_call("recommend_loading_pattern", {"p95_ms": 500})
    assert out["recommended_pattern"] == "spinner"

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="non-empty"):
        compute_flicker_savings([])

    with pytest.raises(ValueError, match="variant must be"):
        render_skeleton_svg(variant="grid")


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "compute_flicker_savings",
        "--args",
        json.dumps({"latencies_ms": [100, 300], "show_delay_ms": 200}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["flicker_avoided_pct"] == 50.0
