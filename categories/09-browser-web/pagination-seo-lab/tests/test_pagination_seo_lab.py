"""Tests for pagination-seo-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pagination_seo_lab as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-pagination-seo-lab"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_audit_pagination_page_valid_and_bad() -> None:
    ok = mod.audit_pagination_page(
        page=2,
        total_pages=4,
        url="https://example.com/blog?page=2",
        canonical="https://example.com/blog?page=2",
        prev_url="https://example.com/blog",
        next_url="https://example.com/blog?page=3",
    )
    assert ok["verdict"] == "valid"
    assert ok["score"] == 100

    bad = mod.audit_pagination_page(
        page=2,
        total_pages=2,
        url="https://example.com/blog?page=2",
        canonical="https://example.com/blog",
        next_url="https://example.com/blog?page=3",
        robots="noindex, nofollow",
    )
    codes = {f["code"] for f in bad["findings"]}
    assert {
        "non_self_canonical_on_paginated_page",
        "missing_prev_link",
        "next_on_last_page",
        "noindex_nofollow_pagination",
    }.issubset(codes)


def test_audit_pagination_series_continuity() -> None:
    res = mod.audit_pagination_series([
        {"page": 1, "total_pages": 2, "url": "https://example.com/p", "canonical": "https://example.com/p", "next_url": "https://example.com/wrong"},
        {"page": 2, "total_pages": 2, "url": "https://example.com/p?page=2", "canonical": "https://example.com/p?page=2", "prev_url": "https://example.com/p"},
    ])
    assert res["continuity_error_count"] == 1
    assert res["continuity_errors"][0]["code"] == "broken_next_chain"


def test_estimate_facet_explosion() -> None:
    res = mod.estimate_facet_explosion(
        facets=[{"name": "brand", "values": 50}, {"name": "color", "values": 20}, {"name": "size", "values": 15}],
        total_pages_avg=4,
        budget_limit=10_000,
    )
    assert res["risk_level"] in ("high", "critical")
    assert res["estimated_total_urls"] == 51 * 21 * 16 * 4
    assert res["recommendations"]


def test_simulate_facet_crawl_policy() -> None:
    out = mod.simulate_facet_crawl_policy(
        urls=[
            "https://example.com/shoes?brand=acme",
            "https://example.com/shoes?sort=price",
            "https://example.com/shoes?color=red",
            "https://example.com/shoes?color=red&size=10&material=leather",
        ],
        indexable_params=["brand"],
    )
    actions = [d["action"] for d in out["decisions"]]
    assert actions == ["index", "canonicalize", "noindex_follow", "block_crawl"]


def test_generate_pagination_links() -> None:
    gen = mod.generate_pagination_links("https://example.com/news", page=2, total_pages=5)
    assert gen["prev_url"] == "https://example.com/news"
    assert gen["next_url"] == "https://example.com/news?page=3"
    assert 'rel="prev"' in gen["http_link_header"]
    assert 'rel="next"' in gen["html_tags"]


def test_generate_pagination_links_first_page() -> None:
    gen = mod.generate_pagination_links("https://example.com/news", page=1, total_pages=1)
    assert gen["prev_url"] is None
    assert gen["next_url"] is None


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("audit_pagination_page", {"page": 0, "total_pages": 2, "url": "https://example.com"})["ok"] is False
    assert mod.handle_tool("generate_pagination_links", {"base_url": "https://example.com", "page": 3, "total_pages": 2})["ok"] is False
    assert mod.handle_tool("estimate_facet_explosion", {"facets": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"base_url": "https://example.com/docs", "page": 1, "total_pages": 3})
    assert mod.main(["--tool", "generate_pagination_links", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["next_url"] == "https://example.com/docs?page=2"
