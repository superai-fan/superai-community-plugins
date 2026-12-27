"""Tests for css-cascade-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import css_cascade_audit as mod

CLEAN_CSS = """
@layer reset, base, components;
@layer base {
  body { color: #111; }
}
@layer components {
  .btn { padding: 8px 16px; }
}
"""

MESSY_CSS = """
@layer base, ui;
@layer extra {
  .x { color: gray; }
}
#app .nav > ul li.active { color: red !important; background: blue !important; }
#sidebar { width: 240px !important; }
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-css-cascade-audit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_analyze_css_layers() -> None:
    clean = mod.analyze_css_layers(CLEAN_CSS)
    assert clean["declared_order"] == ["reset", "base", "components"]
    assert clean["unlayered_rule_count"] == 0

    messy = mod.analyze_css_layers(MESSY_CSS)
    assert messy["undeclared_layers"] == ["extra"]
    assert messy["unlayered_rule_count"] == 2


def test_audit_cascade_debt_clean_and_messy() -> None:
    good = mod.audit_cascade_debt(CLEAN_CSS)
    assert good["score"] == 100
    assert good["grade"] == "A"

    bad = mod.audit_cascade_debt(MESSY_CSS, html='<div style="color: red !important">X</div>')
    codes = {f["code"] for f in bad["findings"]}
    assert {"unlayered_override_risk", "undeclared_layers", "important_usage", "id_selector_weight", "inline_styles"}.issubset(codes)
    assert bad["score"] < 60


def test_count_inline_styles() -> None:
    res = mod.count_inline_styles('<p style="margin:0">A</p><span style="color:red !important">B</span>')
    assert res["inline_style_count"] == 2
    assert res["inline_important_count"] == 1


def test_rank_refactor_targets() -> None:
    ranked = mod.rank_refactor_targets(MESSY_CSS, limit=2)
    assert len(ranked["top_targets"]) == 2
    assert ranked["top_targets"][0]["selector"].startswith("#app")


def test_compare_cascade_debt() -> None:
    cmp = mod.compare_cascade_debt(MESSY_CSS, CLEAN_CSS)
    assert cmp["verdict"] == "improved"
    assert cmp["score_delta"] > 0


def test_empty_css_clean() -> None:
    assert mod.audit_cascade_debt("")["score"] == 100


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("analyze_css_layers", {"css": ".a { color: red;"})["ok"] is False
    assert mod.handle_tool("count_inline_styles", {"html": 123})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"css": CLEAN_CSS})
    assert mod.main(["--tool", "audit_cascade_debt", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
