"""Tests for html-jsonld-gen plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import html_jsonld_gen as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-html-jsonld-gen"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_build_jsonld_article_and_safe_escaping() -> None:
    res = mod.build_jsonld("Article", {
        "headline": "A & B <test>",
        "author": "Alex",
        "datePublished": "2026-03-10",
    })
    assert res["valid"] is True
    assert res["json_ld"]["author"] == {"@type": "Person", "name": "Alex"}
    assert "\\u003c" in res["html_block"]
    assert "\\u0026" in res["html_block"]


def test_build_jsonld_product_and_breadcrumb() -> None:
    prod = mod.build_jsonld("Product", {"name": "Pro", "brand": "Acme", "offers": {"price": "9.99", "priceCurrency": "USD"}})
    assert prod["valid"] is True
    assert prod["json_ld"]["offers"]["@type"] == "Offer"

    bc = mod.build_jsonld("BreadcrumbList", {"itemListElement": [{"name": "Home", "item": "https://example.com/"}, {"name": "Docs", "item": "https://example.com/docs"}]})
    assert bc["valid"] is True
    assert bc["json_ld"]["itemListElement"][1]["position"] == 2


def test_build_howto_jsonld() -> None:
    ht = mod.build_howto_jsonld("Verify Archive", [{"name": "Hash", "text": "Compute SHA-256."}], total_time="PT2M")
    assert ht["valid"] is True
    assert ht["json_ld"]["step"][0]["@type"] == "HowToStep"
    assert ht["json_ld"]["step"][0]["position"] == 1


def test_build_faq_jsonld() -> None:
    faq = mod.build_faq_jsonld([{"question": "Offline?", "answer": "Yes."}])
    assert faq["valid"] is True
    assert faq["json_ld"]["mainEntity"][0]["acceptedAnswer"]["@type"] == "Answer"


def test_bundle_jsonld_graph() -> None:
    a = mod.build_jsonld("Article", {"headline": "H", "author": "A", "datePublished": "2026-01-01"})["json_ld"]
    b = mod.build_faq_jsonld([{"question": "Q", "answer": "A"}])["json_ld"]
    bundled = mod.bundle_jsonld_graph([a, b])
    assert bundled["node_count"] == 2
    assert len(bundled["json_ld"]["@graph"]) == 2
    assert "@context" not in bundled["json_ld"]["@graph"][0]


def test_get_schema_template_and_missing_required() -> None:
    tpl = mod.get_schema_template("SoftwareApplication")
    assert "applicationCategory" in tpl["required"]
    miss = mod.build_jsonld("Product", {"name": "Incomplete"})
    assert miss["valid"] is False
    assert "offers" in miss["missing_required"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("build_jsonld", {"schema_type": "Unknown", "data": {}})["ok"] is False
    assert mod.handle_tool("build_howto_jsonld", {"name": "X", "steps": []})["ok"] is False
    assert mod.handle_tool("bundle_jsonld_graph", {"nodes": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"schema_type": "HowTo"})
    assert mod.main(["--tool", "get_schema_template", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "step" in out["result"]["required"]
