"""Tests for html-print-css-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import html_print_css_kit as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-html-print-css-kit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_generate_and_audit_clean_print_css() -> None:
    gen = mod.generate_print_stylesheet(page_size="A4", orientation="portrait", margin_mm=15)
    assert gen["audit"]["score"] == 100
    assert gen["audit"]["grade"] == "A"
    assert "@page" in gen["css"]
    assert "@media print" in gen["css"]


def test_audit_print_css_flags_issues() -> None:
    bad_css = """
    @page { margin: 2mm; }
    @media print {
      body { background: #111111; color: #fff; }
    }
    """
    audit = mod.audit_print_css(bad_css)
    codes = {f["code"] for f in audit["findings"]}
    assert {"tiny_page_margin", "dark_print_background", "missing_break_inside_avoid"}.issubset(codes)
    assert audit["score"] < 75


def test_extract_print_rules() -> None:
    css = "@page { size: Letter; margin: 12mm; } @media print { .nav { display: none; } }"
    ext = mod.extract_print_rules(css)
    assert ext["page_block_count"] == 1
    assert ext["print_rule_count"] == 1


def test_calc_printable_area_portrait_and_landscape() -> None:
    p = mod.calc_printable_area("A4", orientation="portrait", margin_mm=15)
    assert p["printable_mm"] == {"width": 180.0, "height": 267.0}

    land = mod.calc_printable_area("A4", orientation="landscape", margins_mm={"top": 10, "bottom": 10, "left": 20, "right": 20})
    assert land["printable_mm"] == {"width": 257.0, "height": 190.0}


def test_check_print_readiness_empty() -> None:
    res = mod.check_print_readiness("")
    assert res["ready"] is False


def test_missing_media_print_detected() -> None:
    res = mod.audit_print_css("body { color: black; }")
    codes = {f["code"] for f in res["findings"]}
    assert {"missing_at_page", "missing_media_print"}.issubset(codes)


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("calc_printable_area", {"page_size": "Tabloid"})["ok"] is False
    assert mod.handle_tool("audit_print_css", {"css": "@media print { .a { color: red;"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"page_size": "A4", "margin_mm": 15})
    assert mod.main(["--tool", "calc_printable_area", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["printable_mm"]["width"] == 180.0
