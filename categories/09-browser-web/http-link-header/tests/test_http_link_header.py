"""Tests for http-link-header plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import http_link_header as mod

SAMPLE_HEADER = (
    '<https://example.com/items?page=2>; rel="next"; title="Next, Page", '
    '<https://example.com/items?page=1>; rel="canonical", '
    '<https://cdn.example.com/font.woff2>; rel="preload"; as="font"; type="font/woff2"; crossorigin'
)


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-http-link-header"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_link_header_respects_quotes() -> None:
    parsed = mod.parse_link_header("Link: " + SAMPLE_HEADER)
    assert parsed["count"] == 3
    assert parsed["parse_errors"] == []
    assert parsed["entries"][0]["params"]["title"] == "Next, Page"
    assert parsed["entries"][2]["params"]["crossorigin"] is True


def test_validate_link_header_valid_and_invalid() -> None:
    ok = mod.validate_link_header(SAMPLE_HEADER)
    assert ok["verdict"] == "valid"
    assert ok["score"] == 100

    bad = (
        'https://example.com/bad-no-brackets, '
        '<https://cdn.example.com/f.woff2>; rel="preload"; as="font", '
        '<https://example.com/a>; rel="canonical", '
        '<https://example.com/b>; rel="canonical"'
    )
    rep = mod.validate_link_header(bad)
    ecodes = {e["code"] for e in rep["errors"]}
    wcodes = {w["code"] for w in rep["warnings"]}
    assert {"parse_error", "font_preload_missing_crossorigin"}.issubset(ecodes)
    assert "duplicate_singleton_rel" in wcodes


def test_build_link_header_roundtrip() -> None:
    built = mod.build_link_header([
        {"uri": "https://example.com/p2", "rel": "next"},
        {"uri": "https://cdn.example.com/hero.webp", "rel": "preload", "as": "image"},
    ])
    assert built["count"] == 2
    assert built["validation"]["verdict"] == "valid"
    assert 'as="image"' in built["header"]


def test_filter_links_by_rel() -> None:
    res = mod.filter_links_by_rel(SAMPLE_HEADER, ["next", "canonical"])
    assert res["match_count"] == 2


def test_to_html_link_tags() -> None:
    html = mod.to_html_link_tags(SAMPLE_HEADER)
    assert html["tag_count"] == 3
    assert 'rel="preload"' in html["html_tags"]
    assert "crossorigin" in html["html_tags"]


def test_empty_header_returns_zero() -> None:
    assert mod.parse_link_header("")["count"] == 0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("build_link_header", {"entries": []})["ok"] is False
    assert mod.handle_tool("filter_links_by_rel", {"header": SAMPLE_HEADER, "rels": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"header": SAMPLE_HEADER, "rels": ["canonical"]})
    assert mod.main(["--tool", "filter_links_by_rel", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["match_count"] == 1
