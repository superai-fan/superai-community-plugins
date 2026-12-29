"""Tests for schema-org-auditor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import schema_org_auditor as mod

CTX = mod._SCHEMA_CONTEXT

RICH_HTML = f"""<!doctype html>
<html lang="en">
<head>
  <title>Offline Structured Data Audit Guide for Modern Web Apps</title>
  <meta name="description" content="Learn how to validate JSON-LD, OpenGraph, and Twitter metadata offline with strict Schema.org rich-result checks." />
  <link rel="canonical" href="https://example.com/guides/structured-data" />
  <meta property="og:title" content="Structured Data Audit Guide" />
  <meta property="og:description" content="Validate JSON-LD and social metadata offline." />
  <meta property="og:image" content="https://cdn.example.com/og-guide.png" />
  <meta property="og:url" content="https://example.com/guides/structured-data" />
  <meta property="og:type" content="article" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="Structured Data Audit Guide" />
  <meta name="twitter:description" content="Validate JSON-LD and social metadata offline." />
  <meta name="twitter:image" content="https://cdn.example.com/og-guide.png" />
  <script type="application/ld+json">
  {{
    "@context": "{CTX}",
    "@graph": [
      {{
        "@type": "Article",
        "headline": "Structured Data Audit Guide",
        "author": {{"@type": "Person", "name": "Alex Doe"}},
        "datePublished": "2026-03-10",
        "dateModified": "2026-03-11",
        "image": "https://cdn.example.com/hero.png",
        "publisher": {{"@type": "Organization", "name": "Example Org"}}
      }},
      {{
        "@type": "BreadcrumbList",
        "itemListElement": [
          {{"@type": "ListItem", "position": 1, "name": "Home", "item": "https://example.com/"}},
          {{"@type": "ListItem", "position": 2, "name": "Guides", "item": "https://example.com/guides"}}
        ]
      }}
    ]
  }}
  </script>
</head>
<body><h1>Guide</h1></body>
</html>
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-schema-org-auditor"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_extract_structured_data_handles_graph_and_meta() -> None:
    ext = mod.extract_structured_data(RICH_HTML)
    assert ext["json_ld_block_count"] == 1
    assert len(ext["json_ld_nodes"]) == 2
    assert ext["json_ld_errors"] == []
    assert ext["canonicals"] == ["https://example.com/guides/structured-data"]
    assert ext["opengraph"]["og:type"] == "article"
    assert ext["twitter"]["twitter:card"] == "summary_large_image"


def test_extract_structured_data_catches_malformed_json() -> None:
    bad_html = '<html><head><script type="application/ld+json">{bad json}</script></head></html>'
    ext = mod.extract_structured_data(bad_html)
    assert ext["json_ld_block_count"] == 1
    assert ext["json_ld_nodes"] == []
    assert len(ext["json_ld_errors"]) == 1
    assert "Malformed JSON-LD" in ext["json_ld_errors"][0]["error"]


def test_validate_json_ld_product_and_faq_nested_checks() -> None:
    items = [
        {
            "@context": CTX,
            "@type": "Product",
            "name": "Widget Pro",
            "offers": {"@type": "Offer", "price": "19.99"},
        },
        {
            "@context": CTX,
            "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": "Is it offline?"}],
        },
    ]
    report = mod.validate_json_ld(items)
    assert report["node_count"] == 2
    assert report["eligible_types"] == []
    assert any("priceCurrency" in err for err in report["nodes"][0]["errors"])
    assert any("acceptedAnswer" in err for err in report["nodes"][1]["errors"])


def test_validate_json_ld_org_and_software_application() -> None:
    items = [
        {
            "@context": CTX,
            "@type": "Organization",
            "name": "Example Corp",
            "url": "https://example.com",
            "logo": "https://cdn.example.com/logo.png",
        },
        {
            "@context": CTX,
            "@type": "SoftwareApplication",
            "name": "Schema Checker",
            "applicationCategory": "DeveloperApplication",
            "operatingSystem": "Cross-platform",
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        },
    ]
    report = mod.validate_json_ld(items)
    assert report["error_count"] == 0
    assert report["eligible_types"] == ["Organization", "SoftwareApplication"]


def test_validate_json_ld_article_alias_and_bad_date() -> None:
    node = {
        "@context": CTX,
        "@type": "BlogPosting",
        "headline": "Hello World",
        "author": {"@type": "Person", "name": "Taylor"},
        "datePublished": "not-a-date",
    }
    report = mod.validate_json_ld(node)
    assert report["nodes"][0]["canonical_type"] == "Article"
    assert report["nodes"][0]["rich_result_eligible"] is True
    assert any("ISO-8601" in w for w in report["nodes"][0]["warnings"])


def test_audit_social_meta_flags_noindex_and_duplicates() -> None:
    html = (
        "<html><head>"
        "<title>Short</title>"
        '<meta name="robots" content="noindex, nofollow">'
        '<meta property="og:title" content="One">'
        '<meta property="og:title" content="Two">'
        '<meta name="twitter:card" content="invalid_type">'
        '<link rel="canonical" href="/rel">'
        "</head></html>"
    )
    res = mod.audit_social_meta(html)
    codes = {i["code"] for i in res["issues"]}
    assert {"short_title", "robots_noindex", "duplicate_meta_tag", "invalid_twitter_card", "relative_canonical"}.issubset(codes)


def test_audit_html_seo_scores_rich_vs_bare_html() -> None:
    rich = mod.audit_html_seo(RICH_HTML)
    assert rich["score"] >= 90
    assert rich["grade"] == "A"
    assert set(rich["eligible_rich_results"]) == {"Article", "BreadcrumbList"}

    bare = mod.audit_html_seo("<html><head></head><body>Hello</body></html>")
    assert bare["score"] < 25
    assert bare["grade"] == "F"
    assert bare["action_items"]


def test_generate_json_ld_roundtrip() -> None:
    gen = mod.generate_json_ld(
        "Product",
        {
            "name": "Offline Toolkit",
            "description": "Zero-trust local analyzer.",
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        },
    )
    assert gen["validation"]["rich_result_eligible"] is True
    assert '<script type="application/ld+json">' in gen["script_tag"]
    assert gen["json_ld"]["@context"] == CTX


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("validate_json_ld", {"items": "{bad"})["ok"] is False
    assert mod.handle_tool("generate_json_ld", {"schema_type": "UnknownType", "data": {}})["ok"] is False
    assert mod.handle_tool("audit_html_seo", {})["ok"] is False
    assert mod.handle_tool("unknown_tool", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    payload = json.dumps({"html": RICH_HTML})
    assert mod.main(["--tool", "audit_html_seo", "--args", payload]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "audit_html_seo"
    assert out["result"]["grade"] == "A"
