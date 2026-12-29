"""Tests for sitemap-link-audit plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import sitemap_link_audit as mod  # noqa: E402

SITEMAP_XML = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/</loc><priority>1.0</priority></url>
  <url><loc>http://example.com/old</loc><lastmod>2026-01-01</lastmod></url>
  <url><loc>https://example.com/</loc></url>
</urlset>"""

INDEX_XML = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.com/sitemap-posts.xml</loc></sitemap>
</sitemapindex>"""


def test_parse_sitemap_urlset_and_index() -> None:
    res = mod.handle_tool("parse_sitemap", {"xml": SITEMAP_XML})
    assert res["ok"] is True
    assert res["result"]["kind"] == "urlset"
    assert res["result"]["count"] == 3
    assert res["result"]["unique_count"] == 2
    assert res["result"]["duplicates"] == ["https://example.com/"]
    assert res["result"]["non_https"] == ["http://example.com/old"]

    idx = mod.handle_tool("parse_sitemap", {"xml": INDEX_XML})
    assert idx["ok"] is True
    assert idx["result"]["kind"] == "sitemapindex"
    assert idx["result"]["count"] == 1

    bad = mod.handle_tool("parse_sitemap", {"xml": '<!DOCTYPE x [<!ENTITY a "b">]><urlset/>'})
    assert bad["ok"] is False


def test_audit_html_links() -> None:
    doc = """
    <div id="intro">Intro</div>
    <a href="/docs">Docs</a>
    <a href="/docs">Docs again</a>
    <a href="http://example.org/legacy">Legacy</a>
    <a href="#intro">Valid frag</a>
    <a href="#missing">Broken frag</a>
    <a href="">Empty</a>
    <a href="javascript:void(0)">Unsafe</a>
    <a href="/gone">Gone</a>
    """
    res = mod.handle_tool(
        "audit_html_links",
        {
            "html": doc,
            "base_url": "https://example.com/page",
            "status_map": {"https://example.com/gone": 404, "https://example.com/docs": 200},
        },
    )
    assert res["ok"] is True
    r = res["result"]
    assert r["internal_count"] == 3
    assert r["external_count"] == 1
    assert r["duplicates"] == ["https://example.com/docs"]
    assert r["non_https"] == ["http://example.org/legacy"]
    assert r["missing_fragments"] == ["#missing"]
    assert r["empty_href_count"] == 1
    assert r["unsafe_links"] == ["javascript:void(0)"]
    assert r["broken_links"] == [{"url": "https://example.com/gone", "status": 404}]


def test_check_robots_rules_precedence() -> None:
    robots = """
    User-agent: *
    Disallow: /admin/
    Allow: /admin/public$
    Disallow: /*.json$
    Sitemap: https://example.com/sitemap.xml
    """
    res = mod.handle_tool(
        "check_robots_rules",
        {"robots_txt": robots, "paths": ["/", "/admin/secret", "/admin/public", "/data/test.json"]},
    )
    assert res["ok"] is True
    allowed_map = {d["path"]: d["allowed"] for d in res["result"]["decisions"]}
    assert allowed_map == {
        "/": True,
        "/admin/secret": False,
        "/admin/public": True,
        "/data/test.json": False,
    }
    assert res["result"]["sitemaps"] == ["https://example.com/sitemap.xml"]


def test_analyze_redirect_chains() -> None:
    redirects = {
        "https://example.com/a": "https://example.com/b",
        "https://example.com/b": "https://example.com/c",
        "https://example.com/c": "http://example.com/d",
        "https://example.com/loop1": "https://example.com/loop2",
        "https://example.com/loop2": "https://example.com/loop1",
    }
    res = mod.handle_tool("analyze_redirect_chains", {"redirects": redirects, "max_hops": 2})
    assert res["ok"] is True
    assert len(res["result"]["loops"]) == 2
    assert len(res["result"]["long_chains"]) >= 1
    assert res["result"]["https_downgrades"] == [{"from": "https://example.com/c", "to": "http://example.com/d"}]


def test_compute_crawl_depth() -> None:
    graph = {
        "https://example.com/": ["https://example.com/a", "https://example.com/b"],
        "https://example.com/a": ["https://example.com/c"],
        "https://example.com/orphan": [],
    }
    res = mod.handle_tool("compute_crawl_depth", {"root_url": "https://example.com/", "adjacency": graph})
    assert res["ok"] is True
    assert res["result"]["max_depth"] == 2
    assert res["result"]["reachable_count"] == 4
    assert res["result"]["unreachable"] == ["https://example.com/orphan"]
    assert res["result"]["depth_histogram"] == {"0": 1, "1": 2, "2": 1}


def test_errors_and_cli(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_sitemap", {"xml": 123})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    assert json.loads(capsys.readouterr().out)["plugin_id"] == mod.PLUGIN_ID

    rc = mod.main(["--tool", "check_robots_rules", "--args", json.dumps({"robots_txt": "User-agent: *\nDisallow: /x", "paths": ["/x"]})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["result"]["decisions"][0]["allowed"] is False


def test_manifest_valid() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
