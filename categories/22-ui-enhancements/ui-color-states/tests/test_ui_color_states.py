import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_state_contrast,
    export_states_css,
    generate_button_states,
    handle_tool_call,
    render_states_preview_html,
)
from src.ui_color_states import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-ui-color-states"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_button_states",
        "check_state_contrast",
        "export_states_css",
        "render_states_preview_html",
    }


def test_check_state_contrast_exact():
    bw = check_state_contrast("#000000", "#ffffff")
    assert bw["contrast_ratio"] == 21.0
    assert bw["wcag_aa_text"] is True
    assert bw["wcag_aaa_text"] is True
    assert bw["wcag_non_text_ui"] is True

    low = check_state_contrast("#aaaaaa", "#bbbbbb")
    assert low["wcag_aa_text"] is False
    assert low["wcag_non_text_ui"] is False


def test_generate_button_states_light_and_dark():
    light = generate_button_states("#2563eb", surface_hex="#ffffff", theme="light")
    assert set(light["states"].keys()) == {"default", "hover", "active", "focus_ring", "disabled"}
    assert light["states"]["default"]["fg_hex"] == "#ffffff"
    assert light["interactive_wcag_pass"] is True
    assert light["states"]["focus_ring"]["ui_non_text_pass"] is True

    dark = generate_button_states("#3b82f6", surface_hex="#0f172a", theme="dark")
    assert dark["states"]["hover"]["bg_hex"] != dark["states"]["default"]["bg_hex"]
    assert dark["states"]["focus_ring"]["surface_contrast"] >= 3.0


def test_focus_ring_auto_adjusted_for_low_contrast_base():
    res = generate_button_states("#fde047", surface_hex="#ffffff", theme="light")
    # Bright yellow on white must darken the focus ring to satisfy >=3:1 non-text contrast
    assert res["states"]["focus_ring"]["surface_contrast"] >= 3.0
    assert res["states"]["default"]["fg_hex"] == "#111827"


def test_export_states_css():
    res = export_states_css("#1d4ed8", name="Submit Action")
    assert "--btn-submit-action-bg:" in res["css"]
    assert ":hover:not(:disabled)" in res["css"]
    assert ":focus-visible" in res["css"]
    assert ":disabled" in res["css"]


def test_render_states_preview_html_zero_cdn():
    res = render_states_preview_html("#2563eb", name="Save <Now>")
    out = res["html"]
    assert "Save &lt;Now&gt;" in out
    assert "focus_ring" in out
    assert "https://" not in out
    assert "<script" not in out.lower()


def test_handle_tool_call_and_errors():
    out = handle_tool_call("check_state_contrast", {"fg_hex": "#fff", "bg_hex": "#000"})
    assert out["contrast_ratio"] == 21.0

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    with pytest.raises(ValueError, match="Invalid hex color"):
        check_state_contrast("not-a-color", "#ffffff")

    with pytest.raises(ValueError, match="theme must be"):
        generate_button_states("#2563eb", theme="neon")


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID

    assert main([
        "--tool",
        "generate_button_states",
        "--args",
        json.dumps({"base_hex": "#2563eb"}),
    ]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["interactive_wcag_pass"] is True
