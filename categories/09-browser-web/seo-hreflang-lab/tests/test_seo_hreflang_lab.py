"""Tests for seo-hreflang-lab plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import seo_hreflang_lab as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-seo-hreflang-lab"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_validate_bcp47_tag() -> None:
    ok = mod.validate_bcp47_tag("zh-hans-cn")
    assert ok["valid"] is True
    assert ok["normalized"] == "zh-Hans-CN"
    assert mod.validate_bcp47_tag("x-default")["normalized"] == "x-default"
    assert mod.validate_bcp47_tag("invalid_code_123")["valid"] is False


def test_extract_hreflang_from_html() -> None:
    html = (
        '<link rel="alternate" hreflang="en" href="https://example.com/en" />'
        '<link rel="alternate" hreflang="zh-Hans" href="https://example.com/zh" />'
    )
    ext = mod.extract_hreflang_from_html(html)
    assert ext["alternate_count"] == 2


def test_audit_hreflang_cluster_valid_and_broken() -> None:
    en = "https://example.com/en"
    zh = "https://example.com/zh"
    good = mod.audit_hreflang_cluster({
        en: [{"lang": "en", "url": en}, {"lang": "zh-Hans", "url": zh}, {"lang": "x-default", "url": en}],
        zh: [{"lang": "en", "url": en}, {"lang": "zh-Hans", "url": zh}, {"lang": "x-default", "url": en}],
    })
    assert good["verdict"] == "valid"
    assert good["score"] == 100
    assert good["reciprocal_missing_pairs"] == 0

    broken = mod.audit_hreflang_cluster({
        en: [{"lang": "en", "url": en}, {"lang": "zh-Hans", "url": zh}, {"lang": "zh-Hans", "url": zh}],
        zh: [{"lang": "zh-Hans", "url": zh}],
    })
    codes = {e["code"] for e in broken["errors"]}
    assert {"duplicate_hreflang", "missing_return_tag"}.issubset(codes)
    assert broken["verdict"] == "invalid"


def test_audit_hreflang_cluster_missing_self_ref() -> None:
    res = mod.audit_hreflang_cluster({
        "https://example.com/en": [{"lang": "zh", "url": "https://example.com/zh"}],
    })
    assert any(e["code"] == "missing_self_reference" for e in res["errors"])


def test_generate_sitemap_hreflang_xml() -> None:
    gen = mod.generate_sitemap_hreflang_xml(
        [
            {"lang": "en-us", "url": "https://example.com/en"},
            {"lang": "zh-hans", "url": "https://example.com/zh"},
        ],
        lastmod="2026-03-10",
    )
    assert gen["url_count"] == 2
    assert '<xhtml:link rel="alternate" hreflang="en-US"' in gen["xml"]
    assert "<lastmod>2026-03-10</lastmod>" in gen["xml"]


def test_generate_html_hreflang_tags() -> None:
    gen = mod.generate_html_hreflang_tags([{"lang": "fr-fr", "url": "https://example.com/fr"}])
    assert 'hreflang="fr-FR"' in gen["html_tags"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("audit_hreflang_cluster", {"pages": {}})["ok"] is False
    assert mod.handle_tool("generate_html_hreflang_tags", {"alternates": [{"lang": "bad_123", "url": "https://example.com"}]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"tag": "en-gb"})
    assert mod.main(["--tool", "validate_bcp47_tag", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["normalized"] == "en-GB"
