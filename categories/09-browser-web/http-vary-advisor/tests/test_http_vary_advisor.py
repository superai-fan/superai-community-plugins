"""Tests for superai-http-vary-advisor."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id",
        "slug",
        "name_en",
        "name_zh",
        "version",
        "category",
        "execution_mode",
        "compat",
        "license",
        "intent_tags",
        "summary_en",
        "summary_zh",
        "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-http-vary-advisor"
    assert manifest["slug"] == "http-vary-advisor"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True
    assert len(TOOL_SPEC) == 5
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10
    assert len({t.lower() for t in tags}) == len(tags)


def test_parse_vary_header_deduplicates() -> None:
    resp = handle_tool("parse_vary_header", {"vary": ["Accept-Encoding, Origin", "origin, user-agent"]})
    assert resp["ok"] is True
    res = resp["result"]
    assert res["tokens"] == ["accept-encoding", "origin", "user-agent"]
    assert res["duplicates"] == ["origin"]
    assert res["canonical_header"] == "accept-encoding, origin, user-agent"


def test_audit_vary_wildcard_and_public_conflict() -> None:
    resp = handle_tool("audit_vary_header", {"vary": "*, Accept-Encoding", "cache_control": "public, s-maxage=600"})
    assert resp["ok"] is True
    res = resp["result"]
    codes = {f["code"] for f in res["findings"]}
    assert "vary_wildcard" in codes
    assert "wildcard_combined_with_tokens" in codes
    assert "public_cache_with_vary_wildcard" in codes
    assert res["cacheability"] == "uncacheable"


def test_audit_vary_high_cardinality_headers() -> None:
    resp = handle_tool(
        "audit_vary_header",
        {"vary": "Accept-Encoding, User-Agent, Cookie, Accept-Language", "cache_control": "public, max-age=300"},
    )
    assert resp["ok"] is True
    codes = {f["code"] for f in resp["result"]["findings"]}
    assert "high_cardinality_vary" in codes
    assert "shared_cache_with_private_vary" in codes
    assert "moderate_cardinality_vary" in codes
    assert "too_many_vary_headers" in codes
    assert resp["result"]["score"] < 40


def test_estimate_cache_key_space_variants() -> None:
    wild = handle_tool("estimate_cache_key_space", {"vary": "*"})
    assert wild["ok"] is True
    assert wild["result"]["unbounded"] is True
    assert wild["result"]["risk"] == "critical"

    good = handle_tool("estimate_cache_key_space", {"vary": "Accept-Encoding, Origin", "max_variants": 32})
    assert good["ok"] is True
    assert good["result"]["estimated_variants"] == 24
    assert good["result"]["exceeds_budget"] is False
    assert good["result"]["risk"] == "low"

    custom = handle_tool(
        "estimate_cache_key_space",
        {"vary": "Accept-Encoding, X-Tenant", "cardinalities": {"x-tenant": 50}, "max_variants": 32},
    )
    assert custom["ok"] is True
    assert custom["result"]["estimated_variants"] == 200
    assert custom["result"]["exceeds_budget"] is True


def test_suggest_normalized_vary() -> None:
    resp = handle_tool(
        "suggest_normalized_vary",
        {"vary": "Accept-Encoding, User-Agent, Cookie, Accept-Language, Origin", "allow_origin": False},
    )
    assert resp["ok"] is True
    res = resp["result"]
    assert res["suggested_tokens"] == ["accept-encoding", "sec-ch-ua-mobile", "x-app-locale"]
    actions = {a["header"]: a["action"] for a in res["actions"]}
    assert actions["cookie"] == "drop"
    assert actions["user-agent"] == "replace"
    assert actions["origin"] == "remove"


def test_vary_advisor_summary_good_and_bad() -> None:
    good = handle_tool("vary_advisor_summary", {"vary": "Accept-Encoding"})
    assert good["ok"] is True
    assert good["result"]["cacheability"] == "good"
    assert good["result"]["key_space_risk"] == "low"

    bad = handle_tool("vary_advisor_summary", {"vary": "Accept-Encoding, User-Agent, Cookie"})
    assert bad["ok"] is True
    assert bad["result"]["cacheability"] == "poor"
    assert bad["result"]["key_space_risk"] == "critical"
    assert len(bad["result"]["recommendations"]) >= 3


def test_error_handling_and_cli(capsys) -> None:
    assert handle_tool("missing", {})["ok"] is False
    assert handle_tool("parse_vary_header", {"vary": 123})["ok"] is False
    assert handle_tool("estimate_cache_key_space", {"vary": "Origin", "cardinalities": {"origin": 0}})["ok"] is False

    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "parse_vary_header", "--args", json.dumps({"vary": "Accept-Encoding"})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert main(["--tool", "parse_vary_header", "--args", "{bad"]) == 1
