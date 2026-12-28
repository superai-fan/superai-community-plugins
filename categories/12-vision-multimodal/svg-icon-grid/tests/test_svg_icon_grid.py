"""Tests for svg-icon-grid plugin."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_icon_grid as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category",
    "execution_mode", "compat", "license", "intent_tags",
    "summary_en", "summary_zh", "homepage", "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-icon-grid"
    assert manifest["category"] == "视觉与多模态"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_render_badge_styles_and_escaping() -> None:
    for st in ("rounded", "flat", "pill"):
        res = mod.render_badge("build <v1>", "pass", color="success", style=st)
        assert "&lt;v1&gt;" in res["svg"]
        ET.fromstring(res["svg"])


def test_render_identicon_deterministic() -> None:
    a = mod.render_identicon("user-alpha", size=96)
    b = mod.render_identicon("user-alpha", size=96)
    c = mod.render_identicon("user-beta", size=96)
    assert a["svg"] == b["svg"]
    assert a["hash_prefix"] != c["hash_prefix"]
    assert a["filled_cells"] > 0
    ET.fromstring(a["svg"])


def test_render_progress_ring() -> None:
    res = mod.render_progress_ring(72.5, size=100, label="Coverage")
    assert "72%" in res["svg"] or "73%" in res["svg"]
    assert 'role="progressbar"' in res["svg"]
    ET.fromstring(res["svg"])


def test_render_icon_sheet() -> None:
    res = mod.render_icon_sheet(icons=["check", "lock", "shield", "code"], columns=2, theme="dark")
    assert res["icon_count"] == 4
    ET.fromstring(res["svg"])


def test_audit_svg_snippet_good_and_unsafe() -> None:
    clean = mod.render_badge("status", "ok")["svg"]
    good = mod.audit_svg_snippet(clean)
    assert good["valid_xml"] is True and good["safe"] is True and good["accessible"] is True

    bad_tag = "<scr" + "ipt>alert(1)</scr" + "ipt>"
    unsafe = f'<svg xmlns="http://www.w3.org/2000/svg">{bad_tag}<rect width="10" height="10" onclick="x()"/></svg>'
    bad = mod.audit_svg_snippet(unsafe)
    assert bad["safe"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert "unsafe_element" in codes
    assert "event_handler_attr" in codes
    assert "missing_viewbox" in codes


def test_audit_invalid_xml() -> None:
    res = mod.audit_svg_snippet("<svg><unclosed></svg>")
    assert res["valid_xml"] is False and res["safe"] is False


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("render_badge", {"label": "", "value": "ok"})["ok"] is False
    assert mod.handle_tool("render_icon_sheet", {"icons": ["nonexistent"]})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"seed": "demo"})
    assert mod.main(["--tool", "render_identicon", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    ET.fromstring(out["result"]["svg"])
