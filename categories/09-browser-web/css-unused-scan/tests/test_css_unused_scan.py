"""Tests for css-unused-scan plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import css_unused_scan as mod

SAMPLE_HTML = '<div id="app" class="card active"><p class="lead">Hello</p></div>'
SAMPLE_CSS = """
:root { --bg: #fff; }
.card { padding: 12px; padding: 16px; }
.card { border: 1px solid #ccc; }
.dead-btn { color: red; }
#missing-id { display: none; }
.modal-open { overflow: hidden; }
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-css-unused-scan"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_html_tokens() -> None:
    tok = mod.extract_html_tokens(SAMPLE_HTML)
    assert "div" in tok["tags"]
    assert "card" in tok["classes"]
    assert "app" in tok["ids"]


def test_scan_unused_css_with_safelist() -> None:
    res = mod.scan_unused_css(SAMPLE_CSS, SAMPLE_HTML, safelist=[".modal-*"])
    assert ".dead-btn" in res["unused_selectors"]
    assert "#missing-id" in res["unused_selectors"]
    assert ".modal-open" not in res["unused_selectors"]
    assert res["estimated_bytes_saved"] > 0


def test_find_duplicate_declarations() -> None:
    dups = mod.find_duplicate_declarations(SAMPLE_CSS)
    assert dups["duplicate_selector_count"] == 1
    assert dups["duplicate_selectors"][0]["selector"] == ".card"
    assert dups["duplicate_property_rule_count"] == 1
    assert dups["duplicate_properties"][0]["properties"] == ["padding"]


def test_prune_unused_css() -> None:
    pruned = mod.prune_unused_css(SAMPLE_CSS, SAMPLE_HTML)
    assert ".card" in pruned["pruned_css"]
    assert ".dead-btn" not in pruned["pruned_css"]
    assert pruned["bytes_saved"] > 0


def test_css_usage_summary() -> None:
    s = mod.css_usage_summary(SAMPLE_CSS, SAMPLE_HTML)
    assert 0.0 <= s["used_pct"] <= 100.0
    assert s["unused_count"] == 3


def test_multi_doc_html_list() -> None:
    res = mod.scan_unused_css(SAMPLE_CSS, [SAMPLE_HTML, '<span class="dead-btn">Ok</span>'])
    assert ".dead-btn" not in res["unused_selectors"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("scan_unused_css", {"css": ".a { color: red;", "html": ""})["ok"] is False
    assert mod.handle_tool("extract_html_tokens", {"html": 123})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"css": ".a{color:red} .b{color:blue}", "html": "<div class='a'></div>"})
    assert mod.main(["--tool", "scan_unused_css", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["unused_selectors"] == [".b"]
