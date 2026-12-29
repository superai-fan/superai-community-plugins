import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_zindex_risks,
    extract_stacking_map,
    handle_tool_call,
    propose_zindex_scale,
    render_zindex_svg,
)
from src.ui_zindex_map import main

SAMPLE_CSS = """
.card {
  transform: translateZ(0);
  opacity: 0.9;
}
.iso-wrap {
  isolation: isolate;
}
.dropdown {
  position: absolute;
  z-index: 50;
}
.modal {
  position: fixed;
  z-index: 9999 !important;
}
.tooltip {
  position: absolute;
  z-index: 50;
}
.broken-static {
  z-index: 12;
}
.underlay {
  position: relative;
  z-index: -1;
}
"""


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-ui-zindex-map"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "extract_stacking_map",
        "audit_zindex_risks",
        "propose_zindex_scale",
        "render_zindex_svg",
    }


def test_extract_stacking_map_triggers():
    res = extract_stacking_map(SAMPLE_CSS)
    assert res["summary"]["total_entries"] == 7
    assert res["summary"]["max_z_index"] == 9999
    assert res["summary"]["min_z_index"] == -1
    by_sel = {e["selector"]: e for e in res["entries"]}
    assert "transform" in by_sel[".card"]["triggers"]
    assert "opacity:0.9" in by_sel[".card"]["triggers"]
    assert "isolation:isolate" in by_sel[".iso-wrap"]["triggers"]
    assert by_sel[".modal"]["important"] is True


def test_audit_zindex_risks_flags_all_issues():
    res = audit_zindex_risks(SAMPLE_CSS, magic_threshold=999)
    rules = {i["rule"] for i in res["issues"]}
    assert "z-index-magic-number" in rules
    assert "z-index-important" in rules
    assert "z-index-collision" in rules
    assert "z-index-without-positioning" in rules
    assert "z-index-negative-trap" in rules
    assert "layer-order-inversion" in rules
    assert res["summary"]["passed"] is False


def test_audit_zindex_clean_css_passes():
    clean = """
    :root { --z-modal: 500; --z-toast: 700; }
    .modal { position: fixed; z-index: var(--z-modal); }
    .toast { position: fixed; z-index: var(--z-toast); }
    """
    res = audit_zindex_risks(clean)
    assert res["summary"]["passed"] is True
    assert res["summary"]["errors"] == 0
    assert res["summary"]["warnings"] == 0


def test_propose_zindex_scale_mapping():
    res = propose_zindex_scale(SAMPLE_CSS)
    assert "--z-modal: 500;" in res["root_css"]
    by_sel = {m["selector"]: m for m in res["mappings"]}
    assert by_sel[".modal"]["recommended_token"] == "--z-modal"
    assert by_sel[".dropdown"]["recommended_token"] == "--z-dropdown"
    assert by_sel[".tooltip"]["recommended_token"] == "--z-tooltip"


def test_render_zindex_svg_zero_cdn():
    res = render_zindex_svg(SAMPLE_CSS, title="Layer Chart")
    svg = res["svg"]
    assert svg.startswith("<svg ")
    assert "</svg>" in svg
    assert "Layer Chart" in svg
    assert "magic" in svg
    assert "collision" in svg
    assert "https://" not in svg


def test_handle_tool_call_and_errors():
    out = handle_tool_call("extract_stacking_map", {"css": ".a { isolation: isolate; }"})
    assert out["summary"]["stacking_contexts"] == 1

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})

    with pytest.raises(ValueError, match="magic_threshold"):
        audit_zindex_risks(".a{position:relative;z-index:2}", magic_threshold=5)


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "propose_zindex_scale",
        "--args",
        json.dumps({"css": ".toast { position: fixed; z-index: 9999; }"}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["mappings"][0]["recommended_token"] == "--z-toast"
