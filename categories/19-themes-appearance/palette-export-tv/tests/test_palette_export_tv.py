"""Unit tests for palette-export-tv."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_all_formats,
    export_palette,
    handle_tool_call,
    inspect_palette_table,
    main,
    map_semantic_roles,
)


NESTED_PALETTE = {
    "brand": {
        "primary": "#4f46e5",
        "accent": "#06b6d4",
    },
    "neutral": {
        "bg": "#f8fafc",
        "card": "#ffffff",
        "muted": "#64748b",
        "ink": "#0f172a",
    },
}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-palette-export-tv"
    assert {t["name"] for t in TOOL_SPEC} == {
        "export_palette",
        "export_all_formats",
        "map_semantic_roles",
        "inspect_palette_table",
    }


def test_export_palette_css_and_scss() -> None:
    css = export_palette(NESTED_PALETTE, fmt="css", prefix="ui")
    assert css["color_count"] == 6
    assert "--ui-brand-primary: #4f46e5;" in css["output"]
    scss = export_palette(NESTED_PALETTE, fmt="scss", prefix="ui-theme")
    assert "$ui_theme_palette: (" in scss["output"]
    assert '"neutral-ink": #0f172a,' in scss["output"]


def test_export_palette_json_and_tailwind() -> None:
    js = export_palette(NESTED_PALETTE, fmt="json")
    parsed = json.loads(js["output"])
    assert parsed["brand"]["primary"]["$value"] == "#4f46e5"
    assert parsed["brand"]["primary"]["$type"] == "color"
    tw = export_palette(NESTED_PALETTE, fmt="tailwind")
    assert tw["output"].startswith("export default ")
    assert '"neutral"' in tw["output"]


def test_export_palette_ase_text_and_markdown() -> None:
    ase = export_palette(NESTED_PALETTE, fmt="ase_text", palette_name="Studio")
    assert "ASE-TEXT v1 | Palette: Studio" in ase["output"]
    assert "#4F46E5" in ase["output"]
    md = export_palette(NESTED_PALETTE, fmt="markdown", palette_name="Studio")
    assert "# Studio" in md["output"]
    assert "rgb(79, 70, 229)" in md["output"]


def test_export_all_formats_bundle() -> None:
    bundle = export_all_formats({"main": "#38f", "bg": "#fff"})
    assert bundle["color_count"] == 2
    assert set(bundle["formats"].keys()) == {"css", "scss", "json", "tailwind", "ase_text", "markdown"}
    assert "#3388ff" in bundle["formats"]["css"]


def test_map_semantic_roles_heuristics() -> None:
    mapped = map_semantic_roles(NESTED_PALETTE)
    assert mapped["roles"]["surface"] == "#ffffff"
    assert mapped["roles"]["text"] == "#0f172a"
    assert mapped["roles"]["primary"] in {"#4f46e5", "#06b6d4"}
    assert mapped["text_surface_contrast"] > 15.0


def test_inspect_palette_table_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    tbl = inspect_palette_table({"dark": "#0f172a", "light": "#f8fafc"})
    by_name = {s["name"]: s for s in tbl["swatches"]}
    assert by_name["dark"]["recommended_ink"] == "#ffffff"
    assert by_name["light"]["recommended_ink"] == "#0f172a"
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "export_palette", "--args", '{"palette": {"a": "#112233"}, "fmt": "css"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert "--color-a: #112233;" in out["output"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        export_palette({})
    with pytest.raises(ValueError):
        export_palette({"bad": "not-hex"})
    with pytest.raises(ValueError):
        export_palette({"ok": "#123456"}, fmt="xml")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
