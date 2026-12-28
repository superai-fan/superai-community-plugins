"""Tests for superai-html-microdata-qa."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main
from src import html_microdata_qa as mod

CTX = mod._SCHEMA_CONTEXT

GOOD_HTML = f"""
<article itemscope itemtype="{CTX}/Article">
  <h1 itemprop="headline">Offline Web Parsing</h1>
  <span itemprop="author" itemscope itemtype="{CTX}/Person">
    <span itemprop="name">Alice Example</span>
  </span>
  <time itemprop="datePublished" datetime="2026-05-01">May 1, 2026</time>
  <img itemprop="image" src="https://cdn.example.com/cover.png" alt="Cover">
</article>
<div vocab="{CTX}/" typeof="Organization">
  <a property="url" href="https://example.com"><span property="name">Example Org</span></a>
</div>
"""

BAD_HTML = f"""
<span itemprop="stray">Orphan value</span>
<div itemscope>
  <span itemprop="emptyProp">   </span>
</div>
<div itemscope itemtype="{CTX}/Product">
  <span itemprop="name">Widget</span>
</div>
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
    assert manifest["id"] == PLUGIN_ID == "superai-html-microdata-qa"
    assert manifest["slug"] == "html-microdata-qa"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_extract_microdata_nested() -> None:
    resp = handle_tool("extract_microdata", {"html": GOOD_HTML})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["item_count"] == 1
    article = res["items"][0]
    assert article["properties"]["headline"] == "Offline Web Parsing"
    assert article["properties"]["author"]["properties"]["name"] == "Alice Example"
    assert article["properties"]["datePublished"] == "2026-05-01"
    assert article["properties"]["image"] == "https://cdn.example.com/cover.png"


def test_extract_rdfa_lite() -> None:
    resp = handle_tool("extract_rdfa_lite", {"html": GOOD_HTML})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["item_count"] == 1
    org = res["items"][0]
    assert org["type"] == "Organization"
    assert org["properties"]["url"] == "https://example.com"
    assert org["properties"]["name"] == "Example Org"


def test_validate_structured_items_good_vs_bad() -> None:
    good = handle_tool("validate_structured_items", {"html": GOOD_HTML})
    assert good["ok"] is True
    assert good["result"]["score"] >= 80
    assert good["result"]["total_items"] == 2

    bad = handle_tool("validate_structured_items", {"html": BAD_HTML})
    assert bad["ok"] is True
    codes = {f["code"] for f in bad["result"]["findings"]}
    assert "orphan_itemprop" in codes
    assert "missing_item_type" in codes
    assert "empty_property_value" in codes
    assert "missing_required_property" in codes
    assert bad["result"]["score"] < 60


def test_convert_to_jsonld() -> None:
    resp = handle_tool("convert_to_jsonld", {"html": GOOD_HTML})
    assert resp["ok"] is True
    ld = resp["result"]["jsonld"]
    assert ld["@context"] == CTX
    assert len(ld["@graph"]) == 2
    assert ld["@graph"][0]["@type"] == "Article"
    assert ld["@graph"][0]["author"]["@type"] == "Person"
    assert ld["@graph"][1]["@type"] == "Organization"


def test_microdata_qa_summary_recommendations() -> None:
    resp = handle_tool("microdata_qa_summary", {"html": BAD_HTML})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["microdata_count"] == 2
    assert len(res["recommendations"]) == 3


def test_empty_html_edge_case() -> None:
    resp = handle_tool("microdata_qa_summary", {"html": "<p>Plain text</p>"})
    assert resp["ok"] is True
    assert resp["result"]["validation"]["score"] == 100
    assert resp["result"]["jsonld"]["@graph"] == []


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("extract_microdata", {"html": 123})["ok"] is False
    assert handle_tool("convert_to_jsonld", {"html": GOOD_HTML, "context": 9})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "convert_to_jsonld", "--args", json.dumps({"html": GOOD_HTML})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "convert_to_jsonld", "--args", "{oops"]) == 1
