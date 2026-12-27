"""Tests for html-aria-live-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import html_aria_live_qa as mod

GOOD_HTML = """
<div id="toast" role="status" aria-live="polite" aria-atomic="true">Saved</div>
<div id="confirm" role="dialog" aria-modal="true" aria-labelledby="dlg-t">
  <h2 id="dlg-t">Confirm action</h2>
  <button type="button" tabindex="0">OK</button>
</div>
"""

BAD_HTML = """
<div id="bad-live" role="alert" aria-live="off">Msg</div>
<div id="bad-val" aria-live="loud">Msg</div>
<div id="bad-dlg" role="dialog" aria-labelledby="missing-t"></div>
<div id="unnamed-dlg" role="dialog"></div>
<div tabindex="5">Trap</div>
<div tabindex="abc">Bad</div>
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-html-aria-live-qa"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_aria_regions() -> None:
    ext = mod.extract_aria_regions(GOOD_HTML)
    assert ext["live_region_count"] == 1
    assert ext["dialog_count"] == 1
    assert ext["tabindex_count"] == 1


def test_audit_aria_live_and_focus_good_and_bad() -> None:
    good = mod.audit_aria_live_and_focus(GOOD_HTML)
    assert good["score"] == 100
    assert good["grade"] == "A"

    bad = mod.audit_aria_live_and_focus(BAD_HTML)
    codes = {f["code"] for f in bad["findings"]}
    assert {
        "alert_silenced",
        "invalid_aria_live",
        "dialog_missing_name",
        "positive_tabindex",
        "invalid_tabindex",
        "broken_aria_ref",
    }.issubset(codes)
    assert bad["score"] < 30


def test_check_tabindex_order() -> None:
    res = mod.check_tabindex_order('<div tabindex="2">A</div><span tabindex="0">B</span>')
    assert len(res["positive_traps"]) == 1
    assert len(res["non_interactive_without_role"]) == 1


def test_verify_aria_id_refs() -> None:
    bad = mod.verify_aria_id_refs('<button aria-controls="panel-1"></button>')
    assert bad["all_valid"] is False
    assert bad["broken_refs"][0]["missing_ids"] == ["panel-1"]


def test_generate_live_region_roundtrip() -> None:
    st = mod.generate_live_region("status", "msg-1", "Changes saved")
    assert st["audit"]["score"] == 100

    dlg = mod.generate_live_region("dialog", "del-modal", "Delete item?", label="Confirm")
    assert dlg["audit"]["score"] == 100
    assert 'aria-modal="true"' in dlg["html"]


def test_duplicate_id_flagged() -> None:
    res = mod.audit_aria_live_and_focus('<div id="x"></div><div id="x"></div>')
    assert any(f["code"] == "duplicate_id" for f in res["findings"])


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("generate_live_region", {"kind": "popup", "element_id": "x", "content": "y"})["ok"] is False
    assert mod.handle_tool("audit_aria_live_and_focus", {})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"html": GOOD_HTML})
    assert mod.main(["--tool", "audit_aria_live_and_focus", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
