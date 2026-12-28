"""Tests for http-cache-advisor plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import http_cache_advisor as mod


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-http-cache-advisor"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_cache_headers() -> None:
    parsed = mod.parse_cache_headers({
        "Cache-Control": "public, max-age=60, s-maxage=3600, stale-while-revalidate=120",
        "ETag": 'W/"abc123"',
        "Vary": "Accept-Encoding, Accept-Language",
        "Age": "30",
    })
    assert parsed["directives"]["max-age"] == 60
    assert parsed["directives"]["s-maxage"] == 3600
    assert parsed["etag_weak"] is True
    assert parsed["vary"] == ["accept-encoding", "accept-language"]
    assert parsed["age_seconds"] == 30


def test_compute_freshness_browser_vs_cdn_and_swr() -> None:
    hdrs = {"Cache-Control": "public, max-age=60, s-maxage=300, stale-while-revalidate=60", "Age": "90"}
    res = mod.compute_freshness(hdrs, elapsed_seconds=0)
    assert res["browser"]["state"] == "stale_usable_swr"
    assert res["cdn"]["state"] == "fresh"
    assert res["cdn"]["remaining_ttl_s"] == 210.0

    priv = mod.compute_freshness({"Cache-Control": "private, max-age=120"})
    assert priv["browser"]["cacheable"] is True
    assert priv["cdn"]["state"] == "uncacheable_private"


def test_audit_cache_policy_detects_leakage_and_conflicts() -> None:
    bad = mod.audit_cache_policy({
        "Cache-Control": "public, private, no-store, max-age=600, s-maxage=1200",
        "Set-Cookie": "sid=demo; Secure; HttpOnly",
        "Vary": "User-Agent, *",
    })
    codes = {f["code"] for f in bad["findings"]}
    assert {
        "public_with_set_cookie",
        "conflicting_public_private",
        "no_store_with_max_age",
        "private_with_s_maxage",
        "vary_star",
        "vary_user_agent",
    }.issubset(codes)
    assert bad["score"] < 30

    good = mod.audit_cache_policy({
        "Cache-Control": "public, max-age=31536000, immutable",
        "ETag": '"hash-v1"',
        "Vary": "Accept-Encoding",
    }, resource_type="static")
    assert good["score"] == 100
    assert good["grade"] == "A"


def test_simulate_cache_requests_hit_304_miss() -> None:
    res = mod.simulate_cache_requests(
        response_headers={"Cache-Control": "public, max-age=60", "ETag": '"v1"', "Vary": "Accept-Encoding"},
        requests=[
            {"t": 0, "headers": {"Accept-Encoding": "gzip"}},
            {"t": 20, "headers": {"Accept-Encoding": "gzip"}},
            {"t": 25, "headers": {"Accept-Encoding": "br"}},
            {"t": 90, "headers": {"Accept-Encoding": "gzip", "If-None-Match": '"v1"'}},
        ],
        shared_cache=True,
    )
    decisions = [item["decision"] for item in res["trace"]]
    assert decisions == ["MISS", "HIT", "MISS", "REVALIDATED_304"]
    assert res["effective_hit_ratio_pct"] == 50.0


def test_recommend_cache_header_profiles() -> None:
    rec = mod.recommend_cache_header("hashed_static")
    assert "immutable" in rec["cache_control"]
    sens = mod.recommend_cache_header("sensitive_auth")
    assert "no-store" in sens["cache_control"]


def test_compute_freshness_expires_fallback() -> None:
    res = mod.compute_freshness(
        {
            "Date": "Tue, 10 Mar 2026 12:00:00 GMT",
            "Expires": "Tue, 10 Mar 2026 12:05:00 GMT",
        },
        elapsed_seconds=60,
    )
    assert res["browser"]["lifetime_source"] == "expires"
    assert res["browser"]["freshness_lifetime_s"] == 300.0
    assert res["browser"]["remaining_ttl_s"] == 240.0


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_cache_headers", {"headers": "not-a-dict"})["ok"] is False
    assert mod.handle_tool("recommend_cache_header", {"profile": "unknown"})["ok"] is False
    assert mod.handle_tool("simulate_cache_requests", {"response_headers": {}, "requests": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"profile": "html_document"})
    assert mod.main(["--tool", "recommend_cache_header", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert "must-revalidate" in out["result"]["cache_control"]
