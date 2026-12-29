"""Tests for seo-meta-inspector plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import seo_meta_inspector as mod  # noqa: E402

GOOD_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>SuperAI Plugin Architecture Complete Engineering Guide</title>
  <meta name="description" content="A comprehensive engineering guide covering zero-trust community plugin standards, metadata validation, and safe offline MCP design patterns.">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="canonical" href="https://example.com/guide">
  <meta property="og:title" content="SuperAI Guide">
  <meta property="og:description" content="Zero-trust MCP guide.">
  <meta property="og:image" content="https://example.com/og.png">
  <meta name="twitter:card" content="summary_large_image">
  <script type="application/ld+json">
    {"@context": "https://example.org", "@type": "TechArticle", "headline": "SuperAI Guide"}
  </script>
</head>
<body>
  <h1>Engineering Guide</h1>
  <h2>Overview</h2>
  <img src="https://example.com/diagram.png" alt="Architecture diagram" width="800" height="400">
  <img src="https://example.com/spacer.png" alt="" width="1" height="1">
</body>
</html>"""

POOR_HTML = """<html><head><title>Short</title>
<script type="application/ld+json">{bad json</script>
</head><body>
  <h1>One</h1><h1>Two</h1><h3>Jump</h3><h2></h2>
  <img src="https://example.com/noalt.png">
</body></html>"""


def test_inspect_seo_high_score_page() -> None:
    res = mod.handle_tool("inspect_seo", {"html": GOOD_HTML})
    assert res["ok"] is True
    data = res["result"]
    assert data["score"] == 100
    assert data["meta"]["lang"] == "en"
    assert data["meta"]["canonical"] == "https://example.com/guide"
    assert data["json_ld"]["types"] == ["TechArticle"]
    assert data["images"]["alt_coverage_percent"] == 100.0
    assert data["issues"] == []


def test_inspect_seo_flags_issues() -> None:
    res = mod.handle_tool("inspect_seo", {"html": POOR_HTML})
    assert res["ok"] is True
    codes = {i["code"] for i in res["result"]["issues"]}
    assert res["result"]["score"] < 60
    assert "missing_description" in codes
    assert "invalid_json_ld" in codes
    assert "missing_image_alt" in codes
    assert "multiple_h1" in codes
    assert "skipped_heading_level" in codes


def test_check_headings_missing_h1() -> None:
    res = mod.handle_tool("check_headings", {"html": "<h2>Sub</h2><h3>Deep</h3>"})
    assert res["ok"] is True
    assert res["result"]["h1_count"] == 0
    assert res["result"]["issues"][0]["code"] == "missing_h1"


def test_audit_images_counts() -> None:
    html_doc = (
        '<img src="a.png" alt="Logo" width="10" height="10">'
        '<img src="b.png" alt="">'
        '<img src="c.png">'
    )
    res = mod.handle_tool("audit_images", {"html": html_doc})
    assert res["ok"] is True
    r = res["result"]
    assert r["total_images"] == 3
    assert r["descriptive_alt"] == 1
    assert r["decorative_alt"] == 1
    assert r["missing_alt"] == 1
    assert r["missing_dimensions"] == 2
    assert r["alt_coverage_percent"] == 66.67


def test_parse_json_ld_array_and_errors() -> None:
    doc = '<script type="application/ld+json">[{"@type":"Organization"},{"@type":"WebSite"}]</script>'
    res = mod.handle_tool("parse_json_ld", {"html": doc})
    assert res["ok"] is True
    assert res["result"]["valid_count"] == 2
    assert res["result"]["types"] == ["Organization", "WebSite"]


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {"html": ""})["ok"] is False
    assert mod.handle_tool("inspect_seo", {"html": None})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == mod.PLUGIN_ID

    rc = mod.main(["--tool", "check_headings", "--args", json.dumps({"html": "<h1>Title</h1>"})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["h1_count"] == 1


def test_manifest_valid() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
