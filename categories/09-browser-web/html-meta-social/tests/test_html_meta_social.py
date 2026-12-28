"""Tests for superai-html-meta-social."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

COMPLETE_HTML = """
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>SuperAI Guide</title>
  <meta name="description" content="A concise guide to offline web metadata auditing.">
  <link rel="canonical" href="https://example.com/guide">
  <link rel="icon" href="/favicon.svg">
  <meta property="og:title" content="SuperAI Guide">
  <meta property="og:description" content="A concise guide to offline web metadata auditing.">
  <meta property="og:image" content="https://cdn.example.com/og.png">
  <meta property="og:url" content="https://example.com/guide">
  <meta property="og:type" content="article">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="SuperAI Guide">
</head>
</html>
"""

SPARSE_HTML = """
<html>
<head>
  <title>A Very Long Page Title That Definitely Exceeds Sixty Characters On Search Engine Results Pages</title>
  <meta name="description" content="First">
  <meta name="description" content="Duplicate">
  <link rel="canonical" href="https://example.com/a">
  <link rel="canonical" href="https://example.com/b">
  <meta property="og:image" content="http://cdn.example.com/insecure.png">
  <meta property="og:url" content="https://example.com/other">
</head>
</html>
"""


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-html-meta-social"
    assert manifest["slug"] == "html-meta-social"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_head_metadata() -> None:
    resp = handle_tool("extract_head_metadata", {"html": COMPLETE_HTML})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["lang"] == "en"
    assert res["title"] == "SuperAI Guide"
    assert res["canonical"] == "https://example.com/guide"
    assert len(res["icons"]) == 1


def test_audit_meta_completeness_complete_and_sparse() -> None:
    assert handle_tool("audit_meta_completeness", {"html": COMPLETE_HTML})["result"]["score"] == 100
    bad = handle_tool("audit_meta_completeness", {"html": SPARSE_HTML})["result"]
    codes = {f["code"] for f in bad["findings"]}
    assert "duplicate_canonical" in codes
    assert "duplicate_meta_tags" in codes
    assert "insecure_og_image" in codes
    assert "canonical_og_url_mismatch" in codes
    assert bad["score"] < 60


def test_preview_truncation() -> None:
    resp = handle_tool("preview_truncation", {"html": SPARSE_HTML})
    assert resp["ok"] is True
    google = resp["result"]["previews"]["google_serp"]
    assert google["title"]["truncated"] is True
    assert google["title"]["text"].endswith("…")


def test_generate_missing_meta() -> None:
    resp = handle_tool("generate_missing_meta", {"html": SPARSE_HTML, "fallback_url": "https://example.com/page"})
    assert resp["ok"] is True
    assert "og:title" in resp["result"]["html"]
    assert "twitter:card" in resp["result"]["html"]


def test_head_meta_summary() -> None:
    good = handle_tool("head_meta_summary", {"html": COMPLETE_HTML})
    assert good["ok"] is True
    assert good["result"]["overall_score"] == 100


def test_empty_html_edge_case() -> None:
    resp = handle_tool("audit_meta_completeness", {"html": ""})
    assert resp["ok"] is True
    assert resp["result"]["score"] < 40


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("nope", {})["ok"] is False
    assert handle_tool("extract_head_metadata", {"html": 42})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "head_meta_summary", "--args", json.dumps({"html": COMPLETE_HTML})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "head_meta_summary", "--args", "{bad"]) == 1
