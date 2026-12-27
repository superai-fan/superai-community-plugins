"""Tests for catalog-link-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import catalog_link_audit as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

GOOD_CAT = [
    {"id": "superai-alpha", "slug": "alpha", "homepage": "https://example.com/plugins/alpha"},
    {"id": "superai-beta", "slug": "beta", "homepage": "https://example.com/plugins/beta", "docs_url": "https://docs.example.com/beta"},
]


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-catalog-link-audit"
    assert manifest["category"] == "插件市场与管理"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["zero_trust_verified"] is True


def test_audit_registry_urls_clean_and_issues() -> None:
    ok = mod.audit_registry_urls(GOOD_CAT, allowed_domains=["example.com"])
    assert ok["valid"] is True
    assert ok["urls_checked"] == 3

    bad_cat = [
        {"slug": "insecure", "homepage": "http://user@other.test/p/?a=1&b=2&c=3#top"},
        {"slug": "missing"},
    ]
    bad = mod.audit_registry_urls(bad_cat, allowed_domains=["example.com"])
    assert bad["valid"] is False
    kinds = {i["kind"] for i in bad["issues"]}
    assert {"non_https", "embedded_userinfo", "disallowed_domain", "query_bloat", "unexpected_fragment", "missing_homepage"} <= kinds


def test_check_canonical_homepage_paths() -> None:
    assert mod.check_canonical_homepage_paths(GOOD_CAT, "https://example.com/plugins")["valid"] is True
    bad = mod.check_canonical_homepage_paths([{"slug": "alpha", "homepage": "https://example.com/wrong"}], "https://example.com/plugins")
    assert bad["valid"] is False
    assert bad["mismatch_count"] == 1


def test_detect_duplicate_urls() -> None:
    assert mod.detect_duplicate_urls(GOOD_CAT)["has_duplicates"] is False
    duped = [
        {"slug": "a", "homepage": "https://example.com/plugins/same"},
        {"slug": "b", "homepage": "https://example.com/plugins/same/"},
    ]
    res = mod.detect_duplicate_urls(duped)
    assert res["has_duplicates"] is True
    assert res["duplicate_count"] == 1


def test_summarize_domain_inventory() -> None:
    inv = mod.summarize_domain_inventory(GOOD_CAT)
    assert inv["total_urls"] == 3
    assert inv["unique_domains"] == 2
    assert inv["schemes"] == {"https": 3}


def test_render_link_audit_report() -> None:
    rep = mod.render_link_audit_report(GOOD_CAT, allowed_domains=["example.com"], expected_prefix="https://example.com/plugins")
    assert rep["valid"] is True
    assert "Canonical Path Matches: 2/2" in rep["markdown"]


def test_error_handling_and_envelope() -> None:
    ok = mod.handle_tool("summarize_domain_inventory", {"catalog": GOOD_CAT})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "summarize_domain_inventory"

    assert mod.handle_tool("check_canonical_homepage_paths", {"catalog": GOOD_CAT, "expected_prefix": "http://example.com"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "summarize_domain_inventory", "--args", json.dumps({"catalog": GOOD_CAT})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["unique_domains"] == 2

    assert mod.main(["--tool", "summarize_domain_inventory", "--args", "{bad"]) == 2
