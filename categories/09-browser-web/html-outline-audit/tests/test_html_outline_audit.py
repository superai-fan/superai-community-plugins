"""Tests for html-outline-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import html_outline_audit as mod

GOOD_HTML = """<!doctype html>
<html lang="en">
<head>
  <title>Semantic Document Example</title>
  <meta name="viewport" content="width=device-width, initial-scale=1" />
</head>
<body>
  <header><nav><a href="/">Home</a></nav></header>
  <main>
    <h1 id="intro">Guide</h1>
    <h2 id="setup">Setup</h2>
    <h3 id="install">Install</h3>
    <img src="https://cdn.example.com/diagram.png" alt="Architecture flow diagram" />
  </main>
  <footer>Copyright Example</footer>
</body>
</html>
"""

BAD_HTML = """<html><body>
  <main><h1>First</h1></main>
  <main><h1>Second</h1></main>
  <h4>Skipped</h4>
  <h2></h2>
  <img src="/no-alt.png" />
  <img src="/prefix.png" alt="Image of a chart" />
  <div id="x"></div><div id="x"></div>
</body></html>"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-html-outline-audit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_outline_tree_and_landmarks() -> None:
    out = mod.extract_outline(GOOD_HTML)
    assert out["lang"] == "en"
    assert out["heading_count"] == 3
    assert out["tree"][0]["children"][0]["children"][0]["level"] == 3
    assert out["landmarks"]["main"] == 1


def test_audit_html_semantics_good_and_bad() -> None:
    good = mod.audit_html_semantics(GOOD_HTML)
    assert good["score"] == 100
    assert good["grade"] == "A"

    bad = mod.audit_html_semantics(BAD_HTML)
    codes = {f["code"] for f in bad["findings"]}
    assert {
        "missing_html_lang",
        "missing_title",
        "multiple_main_landmarks",
        "multiple_h1",
        "skipped_heading_level",
        "empty_heading",
        "missing_alt",
        "duplicate_id",
    }.issubset(codes)
    assert bad["score"] < 30


def test_audit_heading_hierarchy_missing_h1() -> None:
    res = mod.audit_heading_hierarchy("<h2>Sub</h2><h3>Deep</h3>")
    assert res["h1_count"] == 0
    assert any(i["code"] == "missing_h1" for i in res["issues"])


def test_audit_image_alts_decorative_and_redundant() -> None:
    res = mod.audit_image_alts('<img src="/deco.png" alt="" /><img src="/c.png" alt="Photo of a dog" />')
    assert res["decorative_count"] == 1
    assert res["missing_alt_count"] == 0
    assert any(i["code"] == "redundant_alt_prefix" for i in res["issues"])


def test_render_outline_markdown() -> None:
    md = mod.render_outline_markdown(GOOD_HTML)
    assert "- H1: Guide (`#intro`)" in md["markdown"]
    assert "  - H2: Setup (`#setup`)" in md["markdown"]
    assert "    - H3: Install (`#install`)" in md["markdown"]


def test_table_missing_caption_detected() -> None:
    res = mod.audit_html_semantics('<html lang="en"><head><title>T</title></head><body><main><h1>H</h1><table><tr><td>1</td></tr></table></main></body></html>')
    assert any(f["code"] == "table_missing_caption" for f in res["findings"])


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("extract_outline", {})["ok"] is False
    assert mod.handle_tool("audit_html_semantics", {"html": 123})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"html": GOOD_HTML})
    assert mod.main(["--tool", "audit_html_semantics", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
