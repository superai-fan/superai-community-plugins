"""Tests for preload-hint-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import preload_hint_lab as mod

BAD_HTML = """
<head>
  <link rel="preload" href="https://cdn.example.com/a.woff2" as="font" />
  <link rel="preload" href="https://cdn.example.com/no-as.png" />
  <link rel="preload" href="https://cdn.example.com/hero.webp" as="image" />
  <link rel="preload" href="https://cdn.example.com/hero.webp" as="image" />
  <link rel="preconnect" href="https://example.com" />
</head>
<body><p>No hero image here</p></body>
"""

GOOD_HTML = """
<head>
  <link rel="preconnect" href="https://cdn.example.com" />
  <link rel="preload" href="https://cdn.example.com/hero.webp" as="image" fetchpriority="high" />
  <link rel="preload" href="https://cdn.example.com/font.woff2" as="font" type="font/woff2" crossorigin="anonymous" />
</head>
<body><img src="https://cdn.example.com/hero.webp" alt="Hero" /></body>
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-preload-hint-lab"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_resource_hints() -> None:
    ext = mod.extract_resource_hints(GOOD_HTML)
    assert ext["hint_count"] == 3
    assert ext["by_rel"] == {"preconnect": 1, "preload": 2}


def test_audit_resource_hints_bad_and_good() -> None:
    bad = mod.audit_resource_hints(BAD_HTML, page_url="https://example.com")
    codes = {f["code"] for f in bad["findings"]}
    assert {
        "font_preload_missing_crossorigin",
        "preload_missing_as",
        "unused_preload_hint",
        "same_origin_preconnect",
        "duplicate_hint",
    }.issubset(codes)
    assert bad["score"] < 40

    good = mod.audit_resource_hints(GOOD_HTML, page_url="https://example.com")
    assert good["score"] == 100
    assert good["grade"] == "A"


def test_recommend_lcp_hints() -> None:
    rec = mod.recommend_lcp_hints(
        page_url="https://example.com/home",
        lcp_image="https://cdn.example.com/hero.webp",
        fonts=["https://cdn.example.com/inter.woff2"],
        critical_css="https://cdn.example.com/main.css",
    )
    assert rec["recommended_count"] == 4
    assert 'fetchpriority="high"' in rec["html_tags"]
    assert "rel=\"preconnect\"" in rec["http_link_header"]


def test_excessive_preconnect_warning() -> None:
    links = "".join(f'<link rel="preconnect" href="https://s{i}.example.org" />' for i in range(6))
    audit = mod.audit_resource_hints(links, page_url="https://example.com", max_preconnect=4)
    assert any(f["code"] == "excessive_preconnect" for f in audit["findings"])


def test_compare_hint_sets() -> None:
    cmp = mod.compare_hint_sets(BAD_HTML, GOOD_HTML)
    assert cmp["verdict"] == "improved"
    assert cmp["score_delta"] > 0


def test_generate_hint_tags() -> None:
    gen = mod.generate_hint_tags([{"rel": "dns-prefetch", "href": "https://cdn.example.com"}])
    assert gen["tag_count"] == 1
    assert 'rel="dns-prefetch"' in gen["html_tags"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("generate_hint_tags", {"hints": []})["ok"] is False
    assert mod.handle_tool("generate_hint_tags", {"hints": [{"rel": "bad", "href": "https://example.com"}]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"html": GOOD_HTML})
    assert mod.main(["--tool", "audit_resource_hints", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["grade"] == "A"
