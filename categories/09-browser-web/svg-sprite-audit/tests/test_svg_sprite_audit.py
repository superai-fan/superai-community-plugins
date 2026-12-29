"""Tests for svg-sprite-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import svg_sprite_audit as mod

GOOD_SVG = """<svg xmlns="http://www.w3.org/2000/svg">
  <symbol id="ic-home" viewBox="0 0 24 24"><path d="M3 12L12 3L21 12" fill="currentColor" /></symbol>
  <symbol id="ic-check" viewBox="0 0 24 24"><path d="M5 12L10 17L19 7" stroke="currentColor" fill="none" /></symbol>
</svg>"""

BAD_SVG = """<svg xmlns="http://www.w3.org/2000/svg">
  <defs><linearGradient id="unused-grad" /></defs>
  <symbol id="dup" viewBox="0 0 24 24"><rect width="20" height="20" fill="#ff0000" /></symbol>
  <symbol id="dup"><circle cx="12" cy="12" r="8" /></symbol>
</svg>"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-svg-sprite-audit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_svg_sprite_and_good_audit() -> None:
    parsed = mod.parse_svg_sprite(GOOD_SVG)
    assert parsed["symbol_count"] == 2
    assert parsed["duplicate_ids"] == []

    audit = mod.audit_svg_sprite(GOOD_SVG)
    assert audit["score"] == 100
    assert audit["grade"] == "A"


def test_audit_svg_sprite_flags_issues() -> None:
    audit = mod.audit_svg_sprite(BAD_SVG, html='<svg><use href="#missing-icon" /></svg>')
    codes = {f["code"] for f in audit["findings"]}
    assert {
        "duplicate_id",
        "symbol_missing_viewbox",
        "unused_def",
        "hardcoded_paint",
        "missing_symbol",
    }.issubset(codes)
    assert audit["score"] <= 40


def test_symbol_weight_report() -> None:
    rep = mod.symbol_weight_report(GOOD_SVG, limit=5)
    assert rep["symbol_count"] == 2
    assert rep["total_symbol_bytes"] > 0


def test_check_sprite_usage() -> None:
    res = mod.check_sprite_usage(GOOD_SVG, '<svg><use href="#ic-home" /></svg>')
    assert res["used_count"] == 1
    assert res["unused_symbols"] == ["ic-check"]


def test_list_theme_blockers() -> None:
    res = mod.list_theme_blockers(BAD_SVG)
    assert res["blocker_count"] == 1
    assert res["blockers"][0]["value"] == "#ff0000"


def test_rejects_doctype_entity() -> None:
    evil = '<!DOCTYPE svg [<!ENTITY x "1">]><svg>&x;</svg>'
    res = mod.handle_tool("parse_svg_sprite", {"svg": evil})
    assert res["ok"] is False
    assert "DOCTYPE" in res["error"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_svg_sprite", {"svg": "<not-svg/>"})["ok"] is False
    assert mod.handle_tool("check_sprite_usage", {"svg": GOOD_SVG, "html": 123})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"svg": GOOD_SVG})
    assert mod.main(["--tool", "audit_svg_sprite", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
