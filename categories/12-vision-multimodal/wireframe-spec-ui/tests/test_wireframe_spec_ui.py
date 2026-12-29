"""Tests for wireframe-spec-ui plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import wireframe_spec_ui as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-wireframe-spec-ui"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_generate_and_validate_presets() -> None:
    for name in ("dashboard", "landing", "settings", "docs"):
        spec = mod.generate_preset_spec(name)["spec"]
        val = mod.validate_wireframe_spec(spec)
        assert val["valid"] is True and val["issues"] == []


def test_validate_catches_overlap_overflow_and_bad_type() -> None:
    bad = {
        "title": "Bad",
        "columns": 12,
        "components": [
            {"id": "a", "type": "card", "col": 0, "row": 0, "col_span": 8, "row_span": 2},
            {"id": "b", "type": "carousel", "col": 6, "row": 1, "col_span": 8, "row_span": 2},
        ],
    }
    res = mod.validate_wireframe_spec(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "overlap" in codes
    assert "column_overflow" in codes
    assert "invalid_type" in codes


def test_compile_wireframe_svg_dark_and_light() -> None:
    spec = mod.generate_preset_spec("dashboard")["spec"]
    spec["title"] = "Dash <v2>"
    dark = mod.compile_wireframe_svg(spec, theme="dark")
    assert dark["accessible"] is True
    assert "&lt;v2&gt;" in dark["svg"]
    assert "<script" not in dark["svg"].lower()
    ET.fromstring(dark["svg"])

    settings = mod.generate_preset_spec("settings")["spec"]
    light = mod.compile_wireframe_svg(settings, theme="light")
    ET.fromstring(light["svg"])


def test_count_components() -> None:
    spec = mod.generate_preset_spec("dashboard")["spec"]
    res = mod.count_components(spec)
    assert res["total"] == 7
    assert res["by_type"]["card"] == 3
    assert res["annotated_count"] >= 2


def test_audit_wireframe_density() -> None:
    spec = mod.generate_preset_spec("dashboard")["spec"]
    res = mod.audit_wireframe_density(spec)
    assert res["grid_size"][0] == 12
    assert 0.5 < res["fill_ratio"] <= 1.0


def test_validation_errors() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("generate_preset_spec", {"preset": "unknown"})["ok"] is False
    assert mod.handle_tool("compile_wireframe_svg", {"spec": {"components": []}})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"preset": "landing"})
    assert mod.main(["--tool", "generate_preset_spec", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["preset"] == "landing"
