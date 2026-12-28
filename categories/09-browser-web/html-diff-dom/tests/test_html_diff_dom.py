"""Tests for html-diff-dom plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import html_diff_dom as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-html-diff-dom"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_normalize_dom_and_equivalence() -> None:
    a = '<div class="b   a" id="main"><p>  Hello   world </p></div>'
    b = '<div id="main" class="a b">\n  <p>Hello world</p>\n</div>'
    eq = mod.check_dom_equivalent(a, b)
    assert eq["equivalent"] is True


def test_diff_html_dom_detects_all_change_types() -> None:
    a = '<div id="app" class="v1"><p>Old text</p><span class="gone">Bye</span></div>'
    b = '<div id="app" class="v2"><p>New text</p><section><span class="gone">Bye</span></section></div>'
    diff = mod.diff_html_dom(a, b)
    assert diff["equal"] is False
    assert diff["summary"]["attr_changes"] == 1
    assert diff["summary"]["text_changes"] == 1
    assert diff["summary"]["added"] == 1
    assert diff["summary"]["moved"] == 1


def test_ignore_attrs_and_tags() -> None:
    a = '<div data-ts="1"><style>.a{}</style><p>Same</p></div>'
    b = '<div data-ts="2"><p>Same</p></div>'
    res = mod.diff_html_dom(a, b, ignore_attrs=["data-ts"], ignore_tags=["style"])
    assert res["equal"] is True
    assert res["similarity_pct"] == 100.0


def test_render_diff_markdown() -> None:
    md_eq = mod.render_diff_markdown("<p>Hi</p>", "<p> Hi </p>")
    assert md_eq["equal"] is True

    md_diff = mod.render_diff_markdown("<div><p>A</p></div>", "<div><p>B</p><span>C</span></div>")
    assert md_diff["equal"] is False
    assert "### Text Changes" in md_diff["markdown"]
    assert "### Added Nodes" in md_diff["markdown"]


def test_dom_stats() -> None:
    stats = mod.dom_stats("<div><p>Hi</p><p>There</p><ul><li>One</li></ul></div>")
    assert stats["element_count"] == 5
    assert stats["max_depth"] == 3
    assert stats["tag_counts"]["p"] == 2


def test_void_tags_handled_cleanly() -> None:
    norm = mod.normalize_dom('<div><img src="/a.png" alt="A"><br><p>Next</p></div>')
    assert '<img alt="A" src="/a.png" />' in norm["canonical_html"]
    assert "<br />" in norm["canonical_html"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("normalize_dom", {"html": 123})["ok"] is False
    assert mod.handle_tool("diff_html_dom", {"html_a": "<p>x</p>"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"html_a": "<p id='1'>a</p>", "html_b": "<p id='1'>a</p>"})
    assert mod.main(["--tool", "check_dom_equivalent", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["equivalent"] is True
