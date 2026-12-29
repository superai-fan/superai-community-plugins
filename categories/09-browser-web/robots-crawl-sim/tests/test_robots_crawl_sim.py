"""Tests for robots-crawl-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import robots_crawl_sim as mod

SAMPLE_ROBOTS = """\ufeff# Sample RFC 9309 robots.txt
User-agent: *
Disallow: /admin/
Disallow: /private/*.json$
Allow: /admin/public/
Allow: /private/status.json$
Crawl-delay: 2

User-agent: Googlebot
User-agent: Bingbot
Disallow: /tmp/

Sitemap: https://example.com/sitemap.xml
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-robots-crawl-sim"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_robots_txt_groups_and_sitemaps() -> None:
    parsed = mod.parse_robots_txt(SAMPLE_ROBOTS)
    assert parsed["group_count"] == 2
    assert parsed["groups"][0]["user_agents"] == ["*"]
    assert parsed["groups"][0]["crawl_delay"] == 2.0
    assert parsed["groups"][1]["user_agents"] == ["Googlebot", "Bingbot"]
    assert parsed["sitemaps"][0]["url"] == "https://example.com/sitemap.xml"
    assert parsed["syntax_issues"] == []


def test_validate_robots_txt_clean_and_errors() -> None:
    clean = mod.validate_robots_txt(SAMPLE_ROBOTS)
    assert clean["verdict"] == "valid"
    assert clean["score"] == 100

    broken = (
        "Disallow: /orphan\n"
        "User-agent: *\n"
        "Disallow: /dup\n"
        "Allow: /dup\n"
        "Unknown-Dir: yes\n"
        "Crawl-delay: -5\n"
        "Host: example.com\n"
        "Sitemap: /relative-sitemap.xml\n"
    )
    report = mod.validate_robots_txt(broken)
    assert report["verdict"] == "invalid"
    error_codes = {e["code"] for e in report["errors"]}
    warning_codes = {w["code"] for w in report["warnings"]}
    assert {"orphan_directive", "negative_crawl_delay", "invalid_sitemap_url"}.issubset(error_codes)
    assert {"conflicting_rule", "unknown_directive", "nonstandard_directive"}.issubset(warning_codes)


def test_simulate_crawl_longest_match_and_wildcards() -> None:
    assert mod.simulate_crawl(SAMPLE_ROBOTS, "https://example.com/admin/secret")["allowed"] is False
    assert mod.simulate_crawl(SAMPLE_ROBOTS, "https://example.com/admin/public/info")["allowed"] is True
    assert mod.simulate_crawl(SAMPLE_ROBOTS, "/private/data.json")["allowed"] is False
    assert mod.simulate_crawl(SAMPLE_ROBOTS, "/private/data.json?v=1")["allowed"] is True
    assert mod.simulate_crawl(SAMPLE_ROBOTS, "/private/status.json")["allowed"] is True


def test_simulate_crawl_specific_user_agent_precedence() -> None:
    # Googlebot has its own group that only disallows /tmp/, so /admin/ is allowed for Googlebot
    g_admin = mod.simulate_crawl(SAMPLE_ROBOTS, "/admin/panel", user_agent="Googlebot/2.1")
    assert g_admin["allowed"] is True
    assert g_admin["matched_group"] == "Googlebot"

    g_tmp = mod.simulate_crawl(SAMPLE_ROBOTS, "/tmp/cache", user_agent="Bingbot")
    assert g_tmp["allowed"] is False


def test_simulate_crawl_allow_wins_tie_and_merges_duplicate_groups() -> None:
    txt = (
        "User-agent: DemoBot\nDisallow: /same\n"
        "User-agent: DemoBot\nAllow: /same\n"
    )
    res = mod.simulate_crawl(txt, "/same/page", user_agent="DemoBot")
    assert res["allowed"] is True
    assert res["reason"] == "matched_allow_rule"


def test_batch_simulate_urls_matrix() -> None:
    res = mod.batch_simulate_urls(
        SAMPLE_ROBOTS,
        ["/", "/admin/panel", "/tmp/x"],
        user_agents=["*", "Googlebot"],
    )
    assert res["total_checks"] == 6
    assert res["per_agent"]["*"]["blocked_urls"] == ["/admin/panel"]
    assert res["per_agent"]["Googlebot"]["blocked_urls"] == ["/tmp/x"]


def test_generate_robots_txt_roundtrip() -> None:
    gen = mod.generate_robots_txt(
        groups=[
            {"user_agents": ["*"], "allow": ["/", "public"], "disallow": ["/admin/", "/admin/"], "crawl_delay": 1},
            {"user_agent": "ArchiveBot", "disallow": ["/"]},
        ],
        sitemaps=["https://example.com/sitemap.xml"],
        comment_header="Generated robots policy",
    )
    assert gen["validation"]["verdict"] == "valid"
    txt = gen["robots_txt"]
    assert "Disallow: /admin/" in txt
    assert txt.count("Disallow: /admin/") == 1
    assert mod.simulate_crawl(txt, "/admin/x")["allowed"] is False
    assert mod.simulate_crawl(txt, "/docs", user_agent="ArchiveBot")["allowed"] is False


def test_empty_robots_allows_everything() -> None:
    res = mod.simulate_crawl("", "https://example.com/anything")
    assert res["allowed"] is True
    assert res["reason"] == "no_matching_group_default_allow"


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("simulate_crawl", {"content": ""})["ok"] is False
    assert mod.handle_tool("generate_robots_txt", {"groups": []})["ok"] is False
    assert mod.handle_tool("batch_simulate_urls", {"content": "", "urls": "not-a-list"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 5

    args = json.dumps({"content": "User-agent: *\nDisallow: /secret\n", "url": "/secret/data"})
    assert mod.main(["--tool", "simulate_crawl", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["allowed"] is False
